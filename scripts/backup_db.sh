#!/usr/bin/env bash
set -euo pipefail

TIMESTAMP=$(date +"%Y%m%d_%H%M%S")
BACKUP_DIR="/var/seetech/backups/db"
KEY_FILE="/etc/seetech/backup.key"
DB_CONTAINER="${DB_CONTAINER:-seetech_prod_mysql}"
DB_NAME="${WORDPRESS_DB_NAME:-wordpress}"
DB_USER="${WORDPRESS_DB_USER:-wordpress}"
DB_PASSWORD="${WORDPRESS_DB_PASSWORD:-}"
ALERT_WEBHOOK="${BACKUP_ALERT_WEBHOOK_URL:-}"
HEALTHCHECK_URL="${BACKUP_DB_HEALTHCHECK_URL:-}"
RCLONE_REMOTE="${BACKUP_RCLONE_REMOTE:-seetech_r2:seetech-backups/db}"
RETENTION_DAYS=14

TEMP_DIR=$(mktemp -d /tmp/db_backup_XXXXXX)
PLAIN_DUMP="${TEMP_DIR}/${DB_NAME}_${TIMESTAMP}.sql"
ENC_BACKUP="${BACKUP_DIR}/${DB_NAME}_${TIMESTAMP}.sql.gpg"
SHA_FILE="${BACKUP_DIR}/${DB_NAME}_${TIMESTAMP}.sql.gpg.sha256"

cleanup() {
    rm -rf "${TEMP_DIR}"
}
trap cleanup EXIT

notify_failure() {
    local exit_code="$1"
    local line_no="$2"
    echo "ERROR: Database backup failed at line ${line_no} (Exit Code: ${exit_code})" >&2
    if [[ -n "${ALERT_WEBHOOK}" ]]; then
        curl -s -X POST -H "Content-Type: application/json" \
            -d "{\"text\":\"[CRITICAL] Database backup failed on $(hostname) at line ${line_no} (Exit Code: ${exit_code})\"}" \
            "${ALERT_WEBHOOK}" || true
    fi
    exit "${exit_code}"
}
trap 'notify_failure $? $LINENO' ERR

mkdir -p "${BACKUP_DIR}"

if [[ ! -f "${KEY_FILE}" ]]; then
    echo "ERROR: Backup key ${KEY_FILE} not found!" >&2
    exit 1
fi

echo "==> [1/5] Dumping MySQL database..."
docker exec -e MYSQL_PWD="${DB_PASSWORD}" "${DB_CONTAINER}" \
    mysqldump --single-transaction --quick --lock-tables=false -u "${DB_USER}" "${DB_NAME}" > "${PLAIN_DUMP}"

echo "==> [2/5] Encrypting dump with GPG (AES-256 + SHA-256 MDC)..."
gpg --batch --yes --symmetric --cipher-algo AES256 --digest-algo SHA256 \
    --pinentry-mode loopback --passphrase-file "${KEY_FILE}" \
    -o "${ENC_BACKUP}" "${PLAIN_DUMP}"

echo "==> [3/5] Verifying encrypted artifact integrity..."
gpg --batch --yes --decrypt --pinentry-mode loopback --passphrase-file "${KEY_FILE}" \
    "${ENC_BACKUP}" > /dev/null
sha256sum "${ENC_BACKUP}" > "${SHA_FILE}"

echo "==> [4/5] Offsite replication via rclone (MANDATORY in production)..."
if [[ "${ENVIRONMENT:-production}" == "production" ]]; then
    if ! command -v rclone &> /dev/null; then
        echo "ERROR: rclone is required in production!" >&2
        exit 1
    fi
    rclone copy "${ENC_BACKUP}" "${RCLONE_REMOTE}"
    rclone copy "${SHA_FILE}" "${RCLONE_REMOTE}"
    rclone check "${ENC_BACKUP}" "${RCLONE_REMOTE}" --one-way 2>/dev/null
fi

echo "==> [5/5] Pruning local backups older than ${RETENTION_DAYS} days..."
find "${BACKUP_DIR}" -type f -name "*.gpg*" -mtime +${RETENTION_DAYS} -delete

if [[ -n "${HEALTHCHECK_URL}" ]]; then
    curl -fsS -m 10 --retry 3 "${HEALTHCHECK_URL}" > /dev/null || {
        echo "WARNING: Healthcheck ping failed, though critical backup steps succeeded." >&2
    }
fi

echo "==> Database backup completed successfully: ${ENC_BACKUP}"
