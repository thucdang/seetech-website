<?php defined( 'ABSPATH' ) || exit;
$hotline = get_option( 'seetech_hotline', '0937 668 993 - 0938 637 063' );
?>
<!doctype html>
<html <?php language_attributes(); ?>>
<head>
	<meta charset="<?php bloginfo( 'charset' ); ?>">
	<meta name="viewport" content="width=device-width, initial-scale=1">
	<?php wp_head(); ?>
</head>
<body <?php body_class(); ?>>
<?php wp_body_open(); ?>
<div class="site-topbar">
	<div class="container">
		<div style="display:flex;flex-wrap:wrap;gap:14px;align-items:center;">
			<span class="topbar-hotline">Hotline: <?php echo esc_html( $hotline ); ?></span>
			<a href="mailto:support@seetech.com.vn">support@seetech.com.vn</a>
		</div>
		<div class="topbar-right">
			<button type="button" class="rfq-trigger-btn js-open-rfq-drawer">
				<span>Giỏ báo giá (RFQ)</span>
				<span class="rfq-badge js-rfq-badge">0</span>
			</button>
		</div>
	</div>
</div>

<header class="site-header">
	<div class="container">
		<a class="brand" href="<?php echo esc_url( home_url( '/' ) ); ?>">
			<img class="brand-logo" src="<?php echo esc_url( get_template_directory_uri() . '/assets/logoweb.png' ); ?>" alt="<?php echo esc_attr( get_bloginfo( 'name' ) ); ?>">
		</a>
		<div class="brand-company">CÔNG TY TNHH CÔNG NGHỆ ĐIỆN - ĐIỆN TỬ SÀI GÒN (SEETECH CO., LTD.)</div>
		<form class="search-form" role="search" method="get" action="<?php echo esc_url( get_post_type_archive_link( 'seetech_product' ) ?: home_url( '/' ) ); ?>">
			<input type="search" name="q" placeholder="Tìm thiết bị Broadcast, Lumantek, Canon, Libec..." value="<?php echo esc_attr( isset( $_GET['q'] ) ? sanitize_text_field( wp_unslash( $_GET['q'] ) ) : get_search_query() ); ?>">
			<button type="submit">Tìm kiếm</button>
		</form>
	</div>
</header>

<nav class="site-nav" aria-label="Menu chính">
	<div class="container">
		<?php
		if ( has_nav_menu( 'primary' ) ) {
			wp_nav_menu(
				array(
					'theme_location' => 'primary',
					'container'      => false,
					'fallback_cb'    => false,
				)
			);
		} else {
			?>
			<ul>
				<li><a href="<?php echo esc_url( home_url( '/' ) ); ?>">Trang chủ</a></li>
				<li><a href="<?php echo esc_url( get_post_type_archive_link( 'seetech_product' ) ); ?>">Sản phẩm</a></li>
				<li><a href="<?php echo esc_url( get_post_type_archive_link( 'seetech_article' ) ); ?>">Tin tức</a></li>
				<li><a href="<?php echo esc_url( home_url( '/contact/' ) ); ?>">Liên hệ</a></li>
			</ul>
			<?php
		}
		?>
	</div>
</nav>
