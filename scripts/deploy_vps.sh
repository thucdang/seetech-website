#!/usr/bin/env bash
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${REPO_DIR}"

if ! command -v docker &> /dev/null; then
    curl -fsSL https://get.docker.com | sh
    sudo usermod -aG docker "${USER}" || true
fi

if ! docker compose version &> /dev/null; then
    echo "ERROR: Docker Compose v2 is required." >&2
    exit 1
fi

if [[ ! -f ".env.prod" ]]; then
    cp .env.example .env.prod
    sed -i "s|ENVIRONMENT=development|ENVIRONMENT=production|g" .env.prod
    sed -i "s|APP_URL=http://localhost:8080|APP_URL=https://www.seetech.com.vn|g" .env.prod
    sed -i "s|replace_with_strong_database_password_32chars|$(openssl rand -hex 20)|g" .env.prod
    sed -i "s|replace_with_strong_root_database_password_32chars|$(openssl rand -hex 20)|g" .env.prod
    sed -i "s|replace_with_strong_admin_password_min_14_chars|$(openssl rand -hex 20)|g" .env.prod
    chmod 600 .env.prod
fi

set -a
source .env.prod
set +a

mkdir -p ./nginx/certbot/conf ./nginx/certbot/www
docker compose -f docker-compose.prod.yml --env-file .env.prod up -d --build

echo "Waiting for MySQL..."
MYSQL_READY=false
for _ in {1..30}; do
    if docker compose -f docker-compose.prod.yml --env-file .env.prod exec -T db mysqladmin ping -h localhost -u root -p"${WORDPRESS_DB_ROOT_PASSWORD}" --silent; then
        MYSQL_READY=true
        break
    fi
    sleep 2
done
if [[ "${MYSQL_READY}" != "true" ]]; then
    echo "ERROR: MySQL did not become ready." >&2
    exit 1
fi

docker compose -f docker-compose.prod.yml --env-file .env.prod run --rm wpcli wp core is-installed --allow-root

echo "Deployment complete. Configure DNS and issue certificates before opening HTTPS."
