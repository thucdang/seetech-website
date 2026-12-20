# WordPress Deployment Guide

## Requirements

- Ubuntu 22.04 or 24.04
- Docker Engine with Compose v2
- DNS records for `seetech.com.vn`, `www.seetech.com.vn` and `admin.seetech.com.vn`

## 1. Prepare secrets

```bash
cp .env.example .env.prod
chmod 600 .env.prod
```

Set:

- `WORDPRESS_DB_NAME`
- `WORDPRESS_DB_USER`
- `WORDPRESS_DB_PASSWORD`
- `WORDPRESS_DB_ROOT_PASSWORD`
- `WORDPRESS_ADMIN_USER`
- `WORDPRESS_ADMIN_PASSWORD`
- `WORDPRESS_ADMIN_EMAIL`

## 2. Start the stack

```bash
bash scripts/deploy_vps.sh
```

The deployment starts Nginx, WordPress, MySQL and the WP-CLI bootstrap. WP-CLI creates the WordPress site, activates `seetech` and `seetech-core`, and configures permalinks.

## 3. Configure HTTPS

After DNS resolves to the VPS:

```bash
docker run --rm \
  -v ./nginx/certbot/conf:/etc/letsencrypt \
  -v ./nginx/certbot/www:/var/www/certbot \
  certbot/certbot certonly --webroot \
  -w /var/www/certbot \
  -d www.seetech.com.vn -d seetech.com.vn -d admin.seetech.com.vn
```

Restart Nginx:

```bash
docker compose -f docker-compose.prod.yml --env-file .env.prod restart nginx
```

## 4. Backup

```bash
set -a
source .env.prod
set +a
bash scripts/backup_db.sh
bash scripts/restore_db.sh /path/to/backup.sql.gpg
```

Database backups use `mysqldump`; WordPress uploads are backed up from the WordPress container.
