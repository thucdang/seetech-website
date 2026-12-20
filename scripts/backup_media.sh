#!/usr/bin/env bash
set -euo pipefail

TIMESTAMP=$(date +"%Y%m%d_%H%M%S")
BACKUP_DIR="/var/seetech/backups/media"
WP_CONTAINER="${WP_CONTAINER:-seetech_prod_wordpress}"
KEY_FILE="/etc/seetech/backup.key"
RCLONE_REMOTE="${BACKUP_RCLONE_REMOTE:-seetech_r2:seetech-backups/media}"
ALERT_WEBHOOK="${BACKUP_ALERT_WEBHOOK_URL:-}"
HEALTHCHECK_URL="${BACKUP_MEDIA_HEALTHCHECK_URL:-}"
RETENTION_DAYS=30

TEMP_DIR=$(mktemp -d /tmp/media_backup_XXXXXX)
TEMP_TAR="${TEMP_DIR}/media_${TIMESTAMP}.tar"
ENC_FILE="${BACKUP_DIR}/media_${TIMESTAMP}.tar.gpg"
SHA_FILE="${BACKUP_DIR}/media_${TIMESTAMP}.tar.gpg.sha256"

cleanup() {
    rm -rf "${TEMP_DIR}"
}
trap cleanup EXIT

notify_failure() {
    local exit_code="$1"
    local line_no="$2"
    echo "ERROR: Media backup failed at line ${line_no} with exit code ${exit_code}!" >&2
    if [[ -n "${ALERT_WEBHOOK}" ]]; then
        curl -s -X POST -H "Content-Type: application/json" \
            -d "{\"text\":\"[CRITICAL] Media backup failed on $(hostname) at line ${line_no} (Exit Code: ${exit_code})\"}" \
            "${ALERT_WEBHOOK}" || true
    fi
    exit "${exit_code}"
}
trap 'notify_failure $? $LINENO' ERR

mkdir -p "${BACKUP_DIR}"

if [[ ! -f "${KEY_FILE}" ]]; then
    echo "ERROR: Encryption key ${KEY_FILE} missing!" >&2
    exit 1
fi

echo "==> [1/5] Archiving WordPress uploads..."
docker exec "${WP_CONTAINER}" tar -cf - -C /var/www/html/wp-content/uploads . > "${TEMP_TAR}"

echo "==> [2/5] Encrypting media archive with GPG (AES-256 + SHA-256 MDC)..."
gpg --batch --yes --symmetric --cipher-algo AES256 --digest-algo SHA256 \
    --pinentry-mode loopback --passphrase-file "${KEY_FILE}" \
    -o "${ENC_FILE}" "${TEMP_TAR}"

echo "==> [3/5] Verifying encrypted artifact integrity..."
gpg --batch --yes --decrypt --pinentry-mode loopback --passphrase-file "${KEY_FILE}" \
    "${ENC_FILE}" > /dev/null
sha256sum "${ENC_FILE}" > "${SHA_FILE}"

echo "==> [4/5] Offsite replication via rclone (MANDATORY in production)..."
if [[ "${ENVIRONMENT:-production}" == "production" ]]; then
    if ! command -v rclone &> /dev/null; then
        echo "ERROR: rclone is required in production!" >&2
        exit 1
    fi
    rclone copy "${ENC_FILE}" "${RCLONE_REMOTE}"
    rclone copy "${SHA_FILE}" "${RCLONE_REMOTE}"
    rclone check "${ENC_FILE}" "${RCLONE_REMOTE}" --one-way 2>/dev/null
fi

echo "==> [5/5] Pruning local backups older than ${RETENTION_DAYS} days..."
find "${BACKUP_DIR}" -type f -name "*.gpg*" -mtime +${RETENTION_DAYS} -delete

if [[ -n "${HEALTHCHECK_URL}" ]]; then
    curl -fsS -m 10 --retry 3 "${HEALTHCHECK_URL}" > /dev/null || {
        echo "WARNING: Healthcheck ping failed, but backup artifacts were created and synced successfully." >&2
    }
fi

echo "==> Media backup completed successfully: ${ENC_FILE}"
