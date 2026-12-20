import asyncio
import html
import io
import logging
import random
import smtplib
from datetime import datetime, timedelta, timezone
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Any
from uuid import UUID

import xlsxwriter
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import get_settings
from app.core.database import get_session_factory
from app.models.rfq import (
    OutboxNotification,
    OutboxStatus,
    Rfq,
    RfqItem,
    RfqNote,
    RfqStatus,
    RfqStatusHistory,
)

logger = logging.getLogger(__name__)


def render_rfq_customer_email(rfq_number: str, contact_person: str, company_name: str, items: list[dict[str, Any]]) -> str:
    rows = "".join(
        f"<tr><td style='padding:6px;border:1px solid #ddd'>{html.escape(i['product_name'])}</td>"
        f"<td style='padding:6px;border:1px solid #ddd'>{html.escape(i['model'])}</td>"
        f"<td style='padding:6px;border:1px solid #ddd'>{int(i['quantity'])}</td></tr>"
        for i in items
    )
    return (
        f"<h2>Xác nhận Yêu cầu Báo giá #{html.escape(rfq_number)}</h2>"
        f"<p>Kính gửi {html.escape(contact_person)} ({html.escape(company_name)}),</p>"
        "<p>SEETECH đã tiếp nhận yêu cầu báo giá của Quý khách. Đội ngũ kỹ sư tư vấn sẽ phản hồi trong vòng 24 giờ làm việc.</p>"
        "<table style='border-collapse:collapse;width:100%'>"
        "<thead><tr><th style='padding:6px;border:1px solid #ddd'>Thiết bị</th>"
        "<th style='padding:6px;border:1px solid #ddd'>Mã / Model</th>"
        "<th style='padding:6px;border:1px solid #ddd'>SL</th></tr></thead>"
        f"<tbody>{rows}</tbody></table>"
        "<p>Hotline hỗ trợ kỹ thuật: 0937 668 993 - 0938 637 063 | support@seetech.com.vn</p>"
    )


def render_rfq_staff_email(
    rfq_number: str,
    company_name: str,
    contact_person: str,
    email: str,
    phone: str,
    customer_notes: str | None,
    items: list[dict[str, Any]],
) -> str:
    items_li = "".join(
        f"<li><strong>{html.escape(i['product_name'])}</strong> ({html.escape(i['model'])}) — SL: {int(i['quantity'])}</li>"
        for i in items
    )
    return (
        f"<h2>[NEW RFQ] {html.escape(rfq_number)} — {html.escape(company_name)}</h2>"
        f"<p><strong>Người liên hệ:</strong> {html.escape(contact_person)} | "
        f"<strong>Email:</strong> {html.escape(email)} | "
        f"<strong>SĐT:</strong> {html.escape(phone)}</p>"
        f"<p><strong>Ghi chú dự án:</strong> {html.escape(customer_notes or 'Không có')}</p>"
        f"<ul>{items_li}</ul>"
    )


async def generate_rfq_number(db: AsyncSession) -> str:
    now = datetime.now(timezone.utc)
    prefix = f"RFQ-{now.strftime('%Y%m')}-"
    existing_count = (
        await db.execute(
            text("SELECT COUNT(*) FROM rfqs WHERE rfq_number LIKE :p"),
            {"p": f"{prefix}%"},
        )
    ).scalar_one()
    return f"{prefix}{int(existing_count) + 1:04d}"


async def submit_rfq_atomic(
    db: AsyncSession,
    *,
    company_name: str,
    contact_person: str,
    email: str,
    phone: str,
    country: str,
    address: str | None,
    customer_notes: str | None,
    items: list[dict[str, Any]],
    source_ip: str | None,
    user_agent: str | None,
) -> tuple[Rfq, bool]:
    """
    Create RFQ, line items, status history, and 2 outbox notification records
    within ONE atomic database transaction. Checks 5-minute duplicate guard.
    """
    settings = get_settings()
    clean_email = email.strip().lower()
    clean_company = company_name.strip()

    async with db.begin():
        # 5-minute duplicate submission guard
        cutoff = datetime.now(timezone.utc) - timedelta(minutes=5)
        recent = (
            await db.execute(
                select(Rfq)
                .where(
                    Rfq.email == clean_email,
                    Rfq.company_name == clean_company,
                    Rfq.created_at >= cutoff,
                )
                .order_by(Rfq.created_at.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
        if recent:
            return recent, True

        rfq_num = await generate_rfq_number(db)
        rfq = Rfq(
            rfq_number=rfq_num,
            company_name=clean_company,
            contact_person=contact_person.strip(),
            email=clean_email,
            phone=phone.strip(),
            country=country.strip() or "Vietnam",
            address=address,
            customer_notes=customer_notes,
            status=RfqStatus.NEW,
            source_ip=source_ip,
            user_agent=user_agent,
        )
        db.add(rfq)
        await db.flush()

        for item in items:
            db.add(
                RfqItem(
                    rfq_id=rfq.id,
                    product_id=item.get("product_id"),
                    product_name=item["product_name"][:255],
                    model=item["model"][:100],
                    quantity=max(1, int(item["quantity"])),
                    customer_notes=item.get("customer_notes"),
                )
            )

        db.add(
            RfqStatusHistory(
                rfq_id=rfq.id,
                from_status=None,
                to_status=RfqStatus.NEW,
                changed_by=None,
                change_notes="Customer submitted quotation request via Public Website",
            )
        )

        # Outbox 1: Customer confirmation
        db.add(
            OutboxNotification(
                rfq_id=rfq.id,
                channel="EMAIL_CUSTOMER_CONFIRMATION",
                recipient=clean_email,
                subject=f"[SEETECH] Xác nhận yêu cầu báo giá #{rfq_num}",
                body_html=render_rfq_customer_email(rfq_num, contact_person, clean_company, items),
                status=OutboxStatus.PENDING,
                attempts=0,
                max_attempts=5,
                lease_generation=0,
            )
        )

        # Outbox 2: Staff alert
        staff_recipient = settings.RFQ_ALERT_RECIPIENTS or "sales@seetech.com.vn"
        db.add(
            OutboxNotification(
                rfq_id=rfq.id,
                channel="EMAIL_STAFF_ALERT",
                recipient=staff_recipient,
                subject=f"[NEW RFQ] {rfq_num} - {clean_company}",
                body_html=render_rfq_staff_email(
                    rfq_num, clean_company, contact_person, clean_email, phone, customer_notes, items
                ),
                status=OutboxStatus.PENDING,
                attempts=0,
                max_attempts=5,
                lease_generation=0,
            )
        )
        return rfq, False


async def manual_resend_outbox(db: AsyncSession, *, notification_id: UUID) -> OutboxNotification | None:
    """
    Manual Resend per v2.4 spec: updates existing row in-place
    (status='PENDING', attempts=0, lease_generation=lease_generation+1), never inserts duplicates.
    """
    async with db.begin():
        row = (
            await db.execute(
                text(
                    """
                    UPDATE outbox_notifications
                    SET status = 'PENDING'::outbox_status_enum,
                        attempts = 0,
                        locked_by_worker = NULL,
                        locked_until = NULL,
                        lease_generation = lease_generation + 1,
                        last_error = NULL,
                        scheduled_at = clock_timestamp(),
                        updated_at = clock_timestamp()
                    WHERE id = :nid
                      AND status IN ('PENDING', 'FAILED', 'SENT', 'CANCELLED')
                    RETURNING id
                    """
                ),
                {"nid": notification_id},
            )
        ).first()
        if not row:
            return None
        return (
            await db.execute(select(OutboxNotification).where(OutboxNotification.id == notification_id))
        ).scalar_one()


def export_rfqs_to_excel_bytes(rfqs: list[Rfq]) -> bytes:
    buf = io.BytesIO()
    wb = xlsxwriter.Workbook(buf, {"in_memory": True})
    hdr = wb.add_format({"bold": True, "bg_color": "#262321", "font_color": "#FFAA00", "border": 1})
    ws = wb.add_worksheet("RFQs")
    ws.write_row(
        0,
        0,
        ["RFQ Number", "Status", "Company", "Contact Person", "Email", "Phone", "Items Count", "Created At", "Customer Notes"],
        hdr,
    )
    for idx, rfq in enumerate(rfqs, start=1):
        ws.write_row(
            idx,
            0,
            [
                rfq.rfq_number,
                rfq.status.value,
                rfq.company_name,
                rfq.contact_person,
                rfq.email,
                rfq.phone,
                len(rfq.items),
                rfq.created_at.isoformat() if rfq.created_at else "",
                rfq.customer_notes or "",
            ],
        )
    ws.set_column(0, 5, 22)
    ws.set_column(8, 8, 40)
    wb.close()
    return buf.getvalue()


def _send_smtp_sync(recipient: str, subject: str, body_html: str) -> None:
    """Blocking SMTP send with strict bounded 20-second socket timeout."""
    settings = get_settings()
    if not settings.SMTP_HOST or "replace_with_" in settings.SMTP_PASSWORD:
        raise RuntimeError("SMTP relay not configured in environment")

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = f"{settings.SMTP_FROM_NAME} <{settings.SMTP_FROM_EMAIL}>"
    msg["To"] = recipient
    msg.attach(MIMEText(body_html, "html", "utf-8"))

    with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=settings.OUTBOX_SMTP_TIMEOUT_SECONDS) as srv:
        srv.ehlo()
        if settings.SMTP_PORT in (587, 25):
            srv.starttls()
            srv.ehlo()
        if settings.SMTP_USER and settings.SMTP_PASSWORD:
            srv.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
        recipients_list = [r.strip() for r in recipient.split(",") if r.strip()]
        srv.sendmail(settings.SMTP_FROM_EMAIL, recipients_list, msg.as_string())


class OutboxDispatcher:
    """
    Transactional Outbox worker guaranteeing At-Least-Once delivery with fencing tokens
    and bounded 20s SMTP socket timeouts.
    """

    def __init__(self, worker_id: str) -> None:
        self.worker_id = worker_id
        self._stop = asyncio.Event()
        self._task: asyncio.Task[Any] | None = None

    async def start(self) -> None:
        self._task = asyncio.create_task(self._loop())

    async def stop(self) -> None:
        self._stop.set()
        if self._task:
            self._task.cancel()
            await asyncio.gather(self._task, return_exceptions=True)

    @staticmethod
    async def claim_next_outbox(db: AsyncSession, worker_id: str) -> dict[str, Any] | None:
        async with db.begin():
            await db.execute(text("SET LOCAL statement_timeout = '5s'"))
            row = (
                await db.execute(
                    text(
                        """
                        WITH candidate AS (
                            SELECT id
                            FROM outbox_notifications
                            WHERE (status = 'PENDING' AND scheduled_at <= clock_timestamp())
                               OR (status = 'PROCESSING' AND locked_until < clock_timestamp())
                            ORDER BY scheduled_at ASC, created_at ASC
                            FOR UPDATE SKIP LOCKED
                            LIMIT 1
                        )
                        UPDATE outbox_notifications o
                        SET status = 'PROCESSING'::outbox_status_enum,
                            locked_by_worker = :worker_id,
                            locked_until = clock_timestamp() + INTERVAL '2 minutes',
                            lease_generation = o.lease_generation + 1,
                            last_attempt_at = clock_timestamp(),
                            updated_at = clock_timestamp()
                        FROM candidate c
                        WHERE o.id = c.id
                        RETURNING o.id, o.recipient, o.subject, o.body_html, o.attempts, o.max_attempts, o.lease_generation
                        """
                    ),
                    {"worker_id": worker_id},
                )
            ).first()
            return dict(row._mapping) if row else None

    @staticmethod
    async def mark_sent(db: AsyncSession, outbox_id: UUID, lease_generation: int) -> bool:
        async with db.begin():
            await db.execute(text("SET LOCAL statement_timeout = '5s'"))
            res = await db.execute(
                text(
                    """
                    UPDATE outbox_notifications
                    SET status = 'SENT'::outbox_status_enum,
                        sent_at = clock_timestamp(),
                        locked_by_worker = NULL,
                        locked_until = NULL,
                        updated_at = clock_timestamp()
                    WHERE id = :oid
                      AND lease_generation = :gen
                      AND status = 'PROCESSING'
                    """
                ),
                {"oid": outbox_id, "gen": lease_generation},
            )
            return res.rowcount == 1

    @staticmethod
    async def schedule_retry_or_fail(
        db: AsyncSession,
        outbox_id: UUID,
        lease_generation: int,
        error_msg: str,
        backoff_seconds: int,
    ) -> bool:
        async with db.begin():
            await db.execute(text("SET LOCAL statement_timeout = '5s'"))
            res = await db.execute(
                text(
                    """
                    UPDATE outbox_notifications
                    SET status = CASE
                            WHEN attempts + 1 >= max_attempts THEN 'FAILED'::outbox_status_enum
                            ELSE 'PENDING'::outbox_status_enum
                        END,
                        attempts = attempts + 1,
                        scheduled_at = clock_timestamp() + (:backoff * INTERVAL '1 second'),
                        locked_by_worker = NULL,
                        locked_until = NULL,
                        lease_generation = lease_generation + 1,
                        last_error = :err,
                        updated_at = clock_timestamp()
                    WHERE id = :oid
                      AND lease_generation = :gen
                      AND status = 'PROCESSING'
                    """
                ),
                {"oid": outbox_id, "gen": lease_generation, "backoff": backoff_seconds, "err": error_msg[:1000]},
            )
            return res.rowcount == 1

    async def _loop(self) -> None:
        settings = get_settings()
        while not self._stop.is_set():
            claimed = None
            try:
                async with get_session_factory()() as db:
                    claimed = await self.claim_next_outbox(db, self.worker_id)
                if claimed:
                    try:
                        await asyncio.to_thread(
                            _send_smtp_sync,
                            claimed["recipient"],
                            claimed["subject"],
                            claimed["body_html"],
                        )
                        async with get_session_factory()() as db:
                            await self.mark_sent(db, claimed["id"], claimed["lease_generation"])
                    except Exception as exc:
                        base = 30 * (2 ** claimed["attempts"])
                        jitter = random.randint(0, 15)
                        async with get_session_factory()() as db:
                            await self.schedule_retry_or_fail(
                                db,
                                claimed["id"],
                                claimed["lease_generation"],
                                f"{type(exc).__name__}: {exc}",
                                base + jitter,
                            )
                else:
                    await asyncio.wait_for(self._stop.wait(), timeout=settings.OUTBOX_POLL_INTERVAL_SECONDS)
            except asyncio.TimeoutError:
                pass
            except asyncio.CancelledError:
                break
            except Exception:
                logger.exception("OutboxDispatcher loop error")
                await asyncio.sleep(settings.OUTBOX_POLL_INTERVAL_SECONDS)
