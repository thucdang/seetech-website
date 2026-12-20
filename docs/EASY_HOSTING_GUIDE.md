# Easy WordPress Hosting

The website is a standard WordPress + MySQL Docker stack. It can run on a 4 vCPU / 8 GB VPS or a managed Docker platform.

## Option 1: Direct VPS deployment

```bash
git clone <repository-url> seetech-website
cd seetech-website
bash scripts/deploy_vps.sh
```

The script creates `.env.prod`, generates database/admin secrets and starts the containers.

## Option 2: Coolify or another Docker Compose panel

1. Create a project from the repository.
2. Select `docker-compose.prod.yml`.
3. Upload `.env.prod` values.
4. Point domains to the VPS.
5. Enable HTTPS.

## WordPress administration

- Public site: `https://www.seetech.com.vn`
- Admin: `https://www.seetech.com.vn/wp-admin` or `https://admin.seetech.com.vn/wp-admin`
- Theme: `SEETECH`
- Plugin: `SEETECH Core`

Use WordPress Admin for pages, products, news, categories, brands, menus and media. RFQ submissions appear under **RFQ Requests**.
