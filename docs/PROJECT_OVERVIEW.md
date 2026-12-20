# SEETECH WordPress Platform

SEETECH is a WordPress + MySQL website for broadcast, livestream and professional AV equipment.

## Architecture

- **CMS:** WordPress 6.8
- **Database:** MySQL 8.4
- **Frontend:** custom `seetech` theme
- **CMS extensions:** `seetech-core` plugin
- **Production proxy:** Nginx with HTTPS

## Content model

The `seetech-core` plugin registers:

- Products (`seetech_product`)
- News articles (`seetech_article`)
- Product categories (`seetech_category`)
- Brands (`seetech_brand`)
- RFQ records in the `wp_seetech_rfqs` MySQL table

The theme renders the home page, product archive/detail, news, static pages and search. Editors manage all content from WordPress Admin.

The `wp seetech import` WP-CLI command imports the existing 64 products, 7 news articles and 11 static pages from `legacy_backup/exports/normalized_database_seed.json`. The bootstrap container runs it automatically.

## Local development

```powershell
Copy-Item .env.example .env.local
docker compose --env-file .env.local up -d
```

Open `http://localhost:8080`. WordPress Admin is at `/wp-admin`.

## Production

Use `docker-compose.prod.yml` and `.env.prod`. The stack contains Nginx, WordPress, MySQL and a one-shot WP-CLI bootstrap container.
