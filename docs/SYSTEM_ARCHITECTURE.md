# WordPress + MySQL System Architecture

## Containers

### Development

- `db`: MySQL 8.4, persistent `mysql_dev_data` volume
- `wordpress`: WordPress 6.8/PHP 8.3, persistent `wordpress_dev_data` volume
- `wpcli`: one-shot bootstrap for WordPress installation, theme/plugin activation and permalinks

### Production

- `nginx`: TLS termination and reverse proxy
- `db`: MySQL 8.4
- `wordpress`: WordPress 6.8/PHP 8.3
- `wpcli`: one-shot WordPress bootstrap

## Files and data

- Theme: `wordpress/wp-content/themes/seetech`
- Plugin: `wordpress/wp-content/plugins/seetech-core`
- MySQL data: `mysql_prod_data` named volume
- WordPress core/uploads: `wordpress_prod_data` named volume
- Theme/plugin source: bind-mounted from the repository

## Request flow

1. Nginx receives HTTP/HTTPS traffic.
2. Nginx proxies public requests to the WordPress Apache container.
3. WordPress reads content and settings from MySQL.
4. WordPress renders the custom theme.
5. RFQ forms submit to `admin-post.php`; the plugin validates the nonce and stores requests in MySQL.

## Security

- Production uses HTTPS and `FORCE_SSL_ADMIN`.
- WordPress login is rate-limited by Nginx.
- RFQ submissions use WordPress nonces and server-side validation.
- Database and WordPress admin credentials belong in `.env.prod`, not source control.
