from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.v1.auth import get_current_admin
from app.core.database import get_db
from app.models.rfq import OutboxNotification, Rfq, RfqNote, RfqStatus, RfqStatusHistory
from app.schemas.envelope import ResponseMeta, error_response, ok_response
from app.services.rfq_service import (
    export_rfqs_to_excel_bytes,
    manual_resend_outbox,
    submit_rfq_atomic,
)

public_router = APIRouter(prefix="/public/rfq", tags=["Public RFQ"])
admin_router = APIRouter(prefix="/admin/rfqs", tags=["Admin RFQ & Outbox"])


class RfqItemInput(BaseModel):
    product_id: UUID | None = None
    product_name: str = Field(..., min_length=1, max_length=255)
    model: str = Field(..., min_length=1, max_length=100)
    quantity: int = Field(default=1, ge=1, le=10000)
    customer_notes: str | None = Field(default=None, max_length=1000)


class PublicRfqSubmitRequest(BaseModel):
    company_name: str = Field(..., min_length=2, max_length=200)
    contact_person: str = Field(..., min_length=2, max_length=150)
    email: str = Field(..., min_length=5, max_length=255)
    phone: str = Field(..., min_length=6, max_length=50)
    country: str = Field(default="Vietnam", max_length=100)
    address: str | None = Field(default=None, max_length=500)
    customer_notes: str | None = Field(default=None, max_length=3000)
    website_hp: str = ""
    items: list[RfqItemInput] = Field(..., min_length=1, max_length=100)

    @field_validator("email")
    @classmethod
    def check_email(cls, v: str) -> str:
        val = v.strip().lower()
        if "@" not in val or "." not in val.split("@")[-1]:
            raise ValueError("Invalid email address")
        return val


@public_router.post("", status_code=status.HTTP_201_CREATED)
async def submit_public_rfq(
    body: PublicRfqSubmitRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    """
    Submit a multi-item B2B RFQ.
    - Enforces silent honeypot anti-spam (`website_hp` must remain empty).
    - Deduplicates identical submissions within 5 minutes.
    - Commits RFQ + Outbox Notifications atomically before any SMTP call.
    """
    if body.website_hp.strip():
        # Silent honeypot discard: do not alert automated bots
        return ok_response(
            {
                "rfq_number": "RFQ-RECEIVED",
                "status": "NEW",
                "message": "Yêu cầu báo giá của Quý khách đã được tiếp nhận.",
            }
        )

    client_ip = request.headers.get("CF-Connecting-IP") or (request.client.host if request.client else None)
    user_agent = request.headers.get("User-Agent")

    rfq, deduplicated = await submit_rfq_atomic(
        db,
        company_name=body.company_name,
        contact_person=body.contact_person,
        email=body.email,
        phone=body.phone,
        country=body.country,
        address=body.address,
        customer_notes=body.customer_notes,
        items=[i.model_dump() for i in body.items],
        source_ip=client_ip,
        user_agent=user_agent,
    )
    return ok_response(
        {
            "rfq_number": rfq.rfq_number,
            "status": rfq.status.value,
            "deduplicated": deduplicated,
            "message": (
                "Yêu cầu báo giá của Quý khách đã được tiếp nhận thành công. "
                "Đội ngũ kỹ sư Seetech sẽ liên hệ trong vòng 24 giờ làm việc."
            ),
        }
    )


@admin_router.get("")
async def list_admin_rfqs(
    status_filter: RfqStatus | None = Query(default=None, alias="status"),
    q: str | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    ctx=Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(Rfq).options(selectinload(Rfq.items)).order_by(Rfq.created_at.desc())
    if status_filter:
        stmt = stmt.where(Rfq.status == status_filter)
    if q:
        term = f"%{q.strip()}%"
        stmt = stmt.where(Rfq.company_name.ilike(term) | Rfq.rfq_number.ilike(term))
    rows = (await db.execute(stmt.offset((page - 1) * page_size).limit(page_size))).scalars().all()
    return ok_response(
        [
            {
                "id": str(r.id),
                "rfq_number": r.rfq_number,
                "company_name": r.company_name,
                "contact_person": r.contact_person,
                "email": r.email,
                "phone": r.phone,
                "status": r.status.value,
                "items_count": len(r.items),
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ],
        meta=ResponseMeta(page=page, page_size=page_size),
    )


@admin_router.get("/export-excel")
async def export_admin_rfqs_excel(
    ctx=Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    rows = (await db.execute(select(Rfq).options(selectinload(Rfq.items)).order_by(Rfq.created_at.desc()))).scalars().all()
    xlsx_bytes = export_rfqs_to_excel_bytes(list(rows))
    return Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="seetech_rfqs_export.xlsx"'},
    )


@admin_router.get("/{rfq_id}")
async def get_admin_rfq_detail(
    rfq_id: UUID,
    ctx=Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    rfq = (await db.execute(select(Rfq).options(selectinload(Rfq.items)).where(Rfq.id == rfq_id))).scalar_one_or_none()
    if not rfq:
        raise HTTPException(status_code=404, detail=error_response("NOT_FOUND", "RFQ not found"))

    history = (
        await db.execute(select(RfqStatusHistory).where(RfqStatusHistory.rfq_id == rfq_id).order_by(RfqStatusHistory.created_at.asc()))
    ).scalars().all()
    notes = (
        await db.execute(select(RfqNote).where(RfqNote.rfq_id == rfq_id).order_by(RfqNote.created_at.asc()))
    ).scalars().all()
    outbox = (
        await db.execute(select(OutboxNotification).where(OutboxNotification.rfq_id == rfq_id).order_by(OutboxNotification.created_at.asc()))
    ).scalars().all()

    return ok_response(
        {
            "id": str(rfq.id),
            "rfq_number": rfq.rfq_number,
            "company_name": rfq.company_name,
            "contact_person": rfq.contact_person,
            "email": rfq.email,
            "phone": rfq.phone,
            "address": rfq.address,
            "customer_notes": rfq.customer_notes,
            "status": rfq.status.value,
            "items": [
                {
                    "id": str(i.id),
                    "product_name": i.product_name,
                    "model": i.model,
                    "quantity": i.quantity,
                    "customer_notes": i.customer_notes,
                }
                for i in rfq.items
            ],
            "history": [
                {
                    "from_status": h.from_status.value if h.from_status else None,
                    "to_status": h.to_status.value,
                    "change_notes": h.change_notes,
                    "created_at": h.created_at.isoformat(),
                }
                for h in history
            ],
            "notes": [
                {"id": str(n.id), "note_text": n.note_text, "created_at": n.created_at.isoformat()} for n in notes
            ],
            "notifications": [
                {
                    "id": str(o.id),
                    "channel": o.channel,
                    "recipient": o.recipient,
                    "status": o.status.value,
                    "attempts": o.attempts,
                    "lease_generation": o.lease_generation,
                    "last_error": o.last_error,
                    "sent_at": o.sent_at.isoformat() if o.sent_at else None,
                }
                for o in outbox
            ],
        }
    )


class RfqStatusChangeBody(BaseModel):
    status: RfqStatus
    notes: str | None = None


@admin_router.patch("/{rfq_id}/status")
async def update_admin_rfq_status(
    rfq_id: UUID,
    body: RfqStatusChangeBody,
    ctx=Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    rfq = (await db.execute(select(Rfq).where(Rfq.id == rfq_id).with_for_update())).scalar_one_or_none()
    if not rfq:
        raise HTTPException(status_code=404, detail=error_response("NOT_FOUND", "RFQ not found"))
    prev_status = rfq.status
    rfq.status = body.status
    rfq.updated_at = datetime.now(timezone.utc)
    db.add(
        RfqStatusHistory(
            rfq_id=rfq.id,
            from_status=prev_status,
            to_status=body.status,
            changed_by=ctx["user"].id,
            change_notes=body.notes,
        )
    )
    await db.commit()
    return ok_response({"id": str(rfq.id), "status": rfq.status.value})


class RfqNoteCreateBody(BaseModel):
    note_text: str = Field(..., min_length=1, max_length=2000)


@admin_router.post("/{rfq_id}/notes")
async def add_admin_rfq_note(
    rfq_id: UUID,
    body: RfqNoteCreateBody,
    ctx=Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    rfq = (await db.execute(select(Rfq).where(Rfq.id == rfq_id))).scalar_one_or_none()
    if not rfq:
        raise HTTPException(status_code=404, detail=error_response("NOT_FOUND", "RFQ not found"))
    note = RfqNote(rfq_id=rfq.id, author_id=ctx["user"].id, note_text=body.note_text.strip(), is_internal_only=True)
    db.add(note)
    await db.commit()
    return ok_response({"id": str(note.id), "note_text": note.note_text})


@admin_router.post("/{rfq_id}/notifications/{notification_id}/retry")
async def retry_admin_rfq_outbox(
    rfq_id: UUID,
    notification_id: UUID,
    ctx=Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    notif = await manual_resend_outbox(db, notification_id=notification_id)
    if not notif or notif.rfq_id != rfq_id:
        raise HTTPException(status_code=404, detail=error_response("NOT_FOUND", "Outbox notification not found or already queued"))
    return ok_response(
        {
            "id": str(notif.id),
            "status": notif.status.value,
            "attempts": notif.attempts,
            "lease_generation": notif.lease_generation,
        }
    )
