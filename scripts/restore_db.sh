#!/usr/bin/env bash
set -euo pipefail

if [ $# -lt 1 ]; then
    echo "Usage: CONFIRM_OVERWRITE_RESTORE=true $0 /path/to/backup.sql.gpg [target_container] [target_clean_db]" >&2
    exit 1
fi

ENC_FILE="$1"
CONTAINER_NAME="${2:-seetech_staging_mysql}"
DB_ROOT_PASSWORD="${WORDPRESS_DB_ROOT_PASSWORD:-}"
TIMESTAMP=$(date +%Y%m%d_%H%M%S)
TARGET_DB="${3:-seetech_restore_${TIMESTAMP}}"
KEY_FILE="/etc/seetech/backup.key"

if [[ ! -f "${ENC_FILE}" ]]; then
    echo "ERROR: Backup archive ${ENC_FILE} not found!" >&2
    exit 1
fi

if [[ ! "${TARGET_DB}" =~ ^[a-zA-Z0-9_]+$ ]]; then
    echo "ERROR: Invalid database name '${TARGET_DB}'. Alphanumeric and underscore only." >&2
    exit 1
fi

if [ "${CONTAINER_NAME}" = "seetech_prod_mysql" ]; then
    if [ "${CONFIRM_OVERWRITE_RESTORE:-false}" != "true" ]; then
        echo "ERROR: Target is PRODUCTION container! Set CONFIRM_OVERWRITE_RESTORE=true to proceed." >&2
        exit 1
    fi
fi

EXISTS_CHECK=$(docker exec -e MYSQL_PWD="${DB_ROOT_PASSWORD}" "${CONTAINER_NAME}" \
    mysql -N -s -u root -e "SELECT SCHEMA_NAME FROM information_schema.SCHEMATA WHERE SCHEMA_NAME='${TARGET_DB}';")
if [ -n "${EXISTS_CHECK}" ]; then
    echo "ERROR: Target database '${TARGET_DB}' already exists! Automatic drop is prohibited." >&2
    exit 1
fi

read -r -p "Type 'RESTORE-CONFIRM' to restore into clean database '${TARGET_DB}' on '${CONTAINER_NAME}': " CONFIRM
if [ "${CONFIRM}" != "RESTORE-CONFIRM" ]; then
    echo "Restoration aborted."
    exit 0
fi

SHA_FILE="${ENC_FILE}.sha256"
if [ -f "${SHA_FILE}" ]; then
    sha256sum -c "${SHA_FILE}"
fi

PLAIN_PIPE="/tmp/restore_${TIMESTAMP}.sql"
rm -f "${PLAIN_PIPE}"
mkfifo -m 600 "${PLAIN_PIPE}"
cleanup() { rm -f "${PLAIN_PIPE}"; }
trap cleanup EXIT

gpg --decrypt --batch --yes --pinentry-mode loopback --passphrase-file "${KEY_FILE}" "${ENC_FILE}" > "${PLAIN_PIPE}" &
GPG_PID=$!

echo "==> Creating clean target database '${TARGET_DB}'..."
docker exec -e MYSQL_PWD="${DB_ROOT_PASSWORD}" "${CONTAINER_NAME}" \
    mysql -u root -e "CREATE DATABASE \`${TARGET_DB}\` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;"

echo "==> Restoring dump into '${TARGET_DB}'..."
docker exec -i -e MYSQL_PWD="${DB_ROOT_PASSWORD}" "${CONTAINER_NAME}" \
    mysql -u root "${TARGET_DB}" < "${PLAIN_PIPE}"
wait ${GPG_PID}

echo "==> Validating schema and core record counts..."
TABLE_COUNT=$(docker exec -e MYSQL_PWD="${DB_ROOT_PASSWORD}" "${CONTAINER_NAME}" \
    mysql -N -s -u root "${TARGET_DB}" -e "SELECT COUNT(*) FROM information_schema.tables WHERE table_schema='${TARGET_DB}';")
echo "Restored tables: ${TABLE_COUNT}"
if [ "${TABLE_COUNT}" -lt 5 ]; then
    echo "CRITICAL: Restored database failed minimum table check!" >&2
    exit 1
fi

echo "==> Clean database restore validated in '${TARGET_DB}'. Live database remains untouched."
