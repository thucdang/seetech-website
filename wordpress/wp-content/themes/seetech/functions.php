<?php
defined( 'ABSPATH' ) || exit;

function seetech_theme_setup() {
	add_theme_support( 'title-tag' );
	add_theme_support( 'post-thumbnails' );
	add_theme_support( 'html5', array( 'search-form', 'comment-form', 'comment-list', 'gallery', 'caption' ) );
	register_nav_menus(
		array(
			'primary' => 'Menu chính',
			'footer'  => 'Menu chân trang',
		)
	);
}
add_action( 'after_setup_theme', 'seetech_theme_setup' );

function seetech_theme_assets() {
	wp_enqueue_style( 'seetech-google-fonts', 'https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap', array(), null );
	wp_enqueue_style( 'seetech-style', get_stylesheet_uri(), array(), '2.0.3' );
	wp_enqueue_script( 'seetech-rfq-basket', get_template_directory_uri() . '/assets/rfq-basket.js', array(), '2.0.0', true );
	wp_localize_script(
		'seetech-rfq-basket',
		'SeetechRfqConfig',
		array(
			'endpoint' => esc_url_raw( rest_url( 'seetech/v1/rfq' ) ),
		)
	);
}
add_action( 'wp_enqueue_scripts', 'seetech_theme_assets' );

function seetech_excerpt( $text, $length = 140 ) {
	$text = wp_strip_all_tags( (string) $text );
	if ( function_exists( 'mb_substr' ) ) {
		return mb_substr( $text, 0, $length ) . ( mb_strlen( $text ) > $length ? '...' : '' );
	}
	return substr( $text, 0, $length );
}

function seetech_product_price_html( $post_id ) {
	$price     = get_post_meta( $post_id, '_seetech_price', true );
	$old_price = get_post_meta( $post_id, '_seetech_old_price', true );
	$contact   = get_post_meta( $post_id, '_seetech_contact_price', true );
	if ( $contact || ! is_numeric( $price ) || (float) $price <= 0 ) {
		return '<span class="card-price">Liên hệ báo giá</span>';
	}
	$out = '<span class="card-price">' . number_format( (float) $price, 0, ',', '.' ) . ' đ</span>';
	if ( is_numeric( $old_price ) && (float) $old_price > (float) $price ) {
		$out .= '<span class="card-old-price">' . number_format( (float) $old_price, 0, ',', '.' ) . ' đ</span>';
	}
	return $out;
}

/**
 * Filter /products/ archive by ?category=, ?brand=, ?sort=, and search ?q= / ?s=.
 */
function seetech_filter_product_archive_query( $query ) {
	if ( is_admin() || ! $query->is_main_query() ) {
		return;
	}
	if ( $query->is_post_type_archive( 'seetech_product' ) || $query->is_tax( array( 'seetech_category', 'seetech_brand' ) ) ) {
		$query->set( 'posts_per_page', 16 );
		$tax_query = array();
		if ( ! empty( $_GET['category'] ) ) {
			$tax_query[] = array(
				'taxonomy' => 'seetech_category',
				'field'    => 'slug',
				'terms'    => sanitize_title( wp_unslash( $_GET['category'] ) ),
			);
		}
		if ( ! empty( $_GET['brand'] ) ) {
			$tax_query[] = array(
				'taxonomy' => 'seetech_brand',
				'field'    => 'slug',
				'terms'    => sanitize_title( wp_unslash( $_GET['brand'] ) ),
			);
		}
		if ( ! empty( $tax_query ) ) {
			$query->set( 'tax_query', $tax_query );
		}
		if ( ! empty( $_GET['q'] ) ) {
			$query->set( 's', sanitize_text_field( wp_unslash( $_GET['q'] ) ) );
		}
		$sort = isset( $_GET['sort'] ) ? sanitize_text_field( wp_unslash( $_GET['sort'] ) ) : '';
		if ( 'name_asc' === $sort ) {
			$query->set( 'orderby', 'title' );
			$query->set( 'order', 'ASC' );
		} elseif ( 'price_asc' === $sort ) {
			$query->set( 'meta_key', '_seetech_price' );
			$query->set( 'orderby', 'meta_value_num' );
			$query->set( 'order', 'ASC' );
		} elseif ( 'price_desc' === $sort ) {
			$query->set( 'meta_key', '_seetech_price' );
			$query->set( 'orderby', 'meta_value_num' );
			$query->set( 'order', 'DESC' );
		}
	}
}
add_action( 'pre_get_posts', 'seetech_filter_product_archive_query' );

function seetech_render_product_card( $post_id ) {
	$brands     = wp_get_post_terms( $post_id, 'seetech_brand', array( 'fields' => 'names' ) );
	$brand_name = ! empty( $brands ) ? $brands[0] : 'SEETECH';
	$sku        = get_post_meta( $post_id, '_seetech_sku', true ) ?: get_post_field( 'post_name', $post_id );
	$specs_raw  = json_decode( (string) get_post_meta( $post_id, '_seetech_specs_json', true ), true );
	$spec_count = is_array( $specs_raw ) ? count( $specs_raw ) : 0;
	$title      = get_the_title( $post_id );
	$slug       = get_post_field( 'post_name', $post_id );
	?>
	<article class="card">
		<div>
			<a class="card-image" href="<?php echo esc_url( get_permalink( $post_id ) ); ?>">
				<?php if ( has_post_thumbnail( $post_id ) ) : ?>
					<?php echo get_the_post_thumbnail( $post_id, 'medium', array( 'loading' => 'lazy', 'alt' => esc_attr( $title ) ) ); ?>
				<?php else : ?>
					<span style="font-size:12px;font-weight:700;color:#888;"><?php echo esc_html( $brand_name . ' • ' . $sku ); ?></span>
				<?php endif; ?>
			</a>
			<div class="card-meta">
				<span><?php echo esc_html( $brand_name ); ?></span>
				<?php if ( $spec_count > 0 ) : ?>
					<span class="card-specs-pill"><?php echo (int) $spec_count; ?> bảng thông số</span>
				<?php endif; ?>
			</div>
			<h3><a href="<?php echo esc_url( get_permalink( $post_id ) ); ?>"><?php echo esc_html( $title ); ?></a></h3>
		</div>
		<div class="card-bottom">
			<div><?php echo wp_kses_post( seetech_product_price_html( $post_id ) ); ?></div>
			<button
				type="button"
				class="add-rfq-btn js-add-rfq"
				data-slug="<?php echo esc_attr( $slug ); ?>"
				data-name="<?php echo esc_attr( $title ); ?>"
				data-model="<?php echo esc_attr( $sku ); ?>"
				data-brand="<?php echo esc_attr( $brand_name ); ?>"
			>
				+ Thêm vào Báo giá (RFQ)
			</button>
		</div>
	</article>
	<?php
}
