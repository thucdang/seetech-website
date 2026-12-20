<?php
/**
 * Plugin Name: SEETECH Core
 * Description: Complete B2B Product Catalog, Multi-Item RFQ Basket, 110x 301 SEO Redirects, Security Hardening, and 1-Click Legacy Importer for SEETECH WordPress.
 * Version: 2.0.0
 * Author: SEETECH
 * Text Domain: seetech-core
 */

defined( 'ABSPATH' ) || exit;

require_once __DIR__ . '/importer.php';
require_once __DIR__ . '/admin.php';
require_once __DIR__ . '/ai-news.php';

/**
 * 1. Register Custom Post Types & Hierarchical Taxonomies.
 */
function seetech_core_register_content() {
	register_post_type(
		'seetech_product',
		array(
			'labels'       => array(
				'name'          => 'Sản phẩm',
				'singular_name' => 'Sản phẩm',
				'add_new_item'  => 'Thêm sản phẩm mới',
				'menu_name'     => 'Sản phẩm',
			),
			'public'        => true,
			'has_archive'   => 'products',
			'rewrite'       => array( 'slug' => 'products', 'with_front' => false ),
			'menu_icon'     => 'dashicons-products',
			'menu_position' => 20,
			'supports'      => array( 'title', 'editor', 'excerpt', 'thumbnail', 'revisions' ),
			'show_in_rest'  => true,
		)
	);

	register_post_type(
		'seetech_article',
		array(
			'labels'       => array(
				'name'          => 'Tin tức & Giải pháp',
				'singular_name' => 'Bài viết',
				'add_new_item'  => 'Thêm bài viết mới',
				'menu_name'     => 'Tin tức',
			),
			'public'        => true,
			'has_archive'   => 'news',
			'rewrite'       => array( 'slug' => 'news', 'with_front' => false ),
			'menu_icon'     => 'dashicons-megaphone',
			'menu_position' => 21,
			'supports'      => array( 'title', 'editor', 'excerpt', 'thumbnail', 'revisions' ),
			'show_in_rest'  => true,
		)
	);

	register_taxonomy(
		'seetech_category',
		'seetech_product',
		array(
			'label'        => 'Danh mục Thiết bị',
			'hierarchical' => true,
			'rewrite'      => array( 'slug' => 'product-category', 'with_front' => false, 'hierarchical' => true ),
			'show_in_rest' => true,
		)
	);

	register_taxonomy(
		'seetech_brand',
		'seetech_product',
		array(
			'label'        => 'Thương hiệu / Hãng',
			'hierarchical' => false,
			'rewrite'      => array( 'slug' => 'brand', 'with_front' => false ),
			'show_in_rest' => true,
		)
	);
}
add_action( 'init', 'seetech_core_register_content' );

/**
 * 2. Database Tables (wp_seetech_rfqs & wp_seetech_redirects).
 */
function seetech_core_create_tables() {
	global $wpdb;
	$charset = $wpdb->get_charset_collate();
	require_once ABSPATH . 'wp-admin/includes/upgrade.php';

	$rfq_table = $wpdb->prefix . 'seetech_rfqs';
	$sql_rfq   = "CREATE TABLE {$rfq_table} (
		id bigint(20) unsigned NOT NULL AUTO_INCREMENT,
		rfq_number varchar(32) NOT NULL DEFAULT '',
		created_at datetime NOT NULL,
		name varchar(120) NOT NULL,
		email varchar(190) NOT NULL,
		phone varchar(40) NOT NULL DEFAULT '',
		company varchar(190) NOT NULL DEFAULT '',
		address varchar(255) NOT NULL DEFAULT '',
		message text NOT NULL,
		items_json longtext,
		items_count int(11) NOT NULL DEFAULT 0,
		status varchar(32) NOT NULL DEFAULT 'NEW',
		admin_notes text,
		mail_status varchar(24) NOT NULL DEFAULT 'PENDING',
		source_ip varchar(64) NOT NULL DEFAULT '',
		PRIMARY KEY (id),
		KEY rfq_number (rfq_number),
		KEY status (status),
		KEY created_at (created_at)
	) {$charset};";
	dbDelta( $sql_rfq );

	$redir_table = $wpdb->prefix . 'seetech_redirects';
	$sql_redir   = "CREATE TABLE {$redir_table} (
		id bigint(20) unsigned NOT NULL AUTO_INCREMENT,
		source_path varchar(500) NOT NULL,
		target_path varchar(500) NOT NULL,
		http_code int(11) NOT NULL DEFAULT 301,
		hits bigint(20) unsigned NOT NULL DEFAULT 0,
		PRIMARY KEY (id),
		UNIQUE KEY source_path (source_path(191))
	) {$charset};";
	dbDelta( $sql_redir );
}

function seetech_core_activate() {
	seetech_core_register_content();
	seetech_core_create_tables();
	flush_rewrite_rules();
}
register_activation_hook( __FILE__, 'seetech_core_activate' );

/**
 * 3. Product Custom Fields Meta Box.
 */
function seetech_core_add_product_meta_box() {
	add_meta_box(
		'seetech-product-details',
		'Thông tin Thiết bị Broadcast & B2B',
		'seetech_core_render_product_meta',
		'seetech_product',
		'normal',
		'high'
	);
}
add_action( 'add_meta_boxes', 'seetech_core_add_product_meta_box' );

function seetech_core_render_product_meta( $post ) {
	wp_nonce_field( 'seetech_product_meta', 'seetech_product_meta_nonce' );
	$fields = array(
		'_seetech_sku'              => 'Model / Mã SKU',
		'_seetech_price'            => 'Giá bán (VND - bỏ trống nếu Giá liên hệ)',
		'_seetech_old_price'        => 'Giá cũ gạch ngang (VND)',
		'_seetech_short_highlights' => 'Điểm nổi bật (ngăn cách bởi | )',
		'_seetech_gallery_ids'      => 'ID Ảnh Gallery (ngăn cách bởi dấu phẩy)',
	);

	foreach ( $fields as $key => $label ) {
		$value = get_post_meta( $post->ID, $key, true );
		printf(
			'<p><label for="%1$s"><strong>%2$s</strong></label><br><input class="widefat" id="%1$s" name="%1$s" value="%3$s"></p>',
			esc_attr( $key ),
			esc_html( $label ),
			esc_attr( $value )
		);
	}

	$stock         = get_post_meta( $post->ID, '_seetech_stock_status', true ) ?: 'IN_STOCK';
	$contact_price = get_post_meta( $post->ID, '_seetech_contact_price', true );
	$is_featured   = get_post_meta( $post->ID, '_seetech_is_featured', true );
	?>
	<p>
		<label><strong>Tình trạng kho</strong></label><br>
		<select name="_seetech_stock_status">
			<option value="IN_STOCK" <?php selected( $stock, 'IN_STOCK' ); ?>>Còn hàng (IN_STOCK)</option>
			<option value="OUT_OF_STOCK" <?php selected( $stock, 'OUT_OF_STOCK' ); ?>>Hết hàng (OUT_OF_STOCK)</option>
			<option value="ORDER_LEADTIME" <?php selected( $stock, 'ORDER_LEADTIME' ); ?>>Đặt hàng (ORDER_LEADTIME)</option>
		</select>
	</p>
	<p>
		<label><input type="checkbox" name="_seetech_contact_price" value="1" <?php checked( $contact_price, '1' ); ?>> Hiển thị "Liên hệ báo giá B2B"</label><br>
		<label><input type="checkbox" name="_seetech_is_featured" value="1" <?php checked( $is_featured, '1' ); ?>> Ghim lên mục Sản phẩm Tiêu biểu (Trang chủ)</label>
	</p>
	<?php
	$specs_json = get_post_meta( $post->ID, '_seetech_specs_json', true ) ?: '[]';
	$pdfs_json  = get_post_meta( $post->ID, '_seetech_pdfs_json', true ) ?: '[]';
	?>
	<p>
		<label><strong>Bảng Thông số Kỹ thuật (JSON - tự động nạp từ Datasheet/Web30s)</strong></label><br>
		<textarea name="_seetech_specs_json" rows="5" class="widefat code"><?php echo esc_textarea( $specs_json ); ?></textarea>
	</p>
	<p>
		<label><strong>Tài liệu Datasheet PDF (JSON)</strong></label><br>
		<textarea name="_seetech_pdfs_json" rows="2" class="widefat code"><?php echo esc_textarea( $pdfs_json ); ?></textarea>
	</p>
	<?php
}

function seetech_core_save_product_meta( $post_id ) {
	if (
		! isset( $_POST['seetech_product_meta_nonce'] )
		|| ! wp_verify_nonce( sanitize_text_field( wp_unslash( $_POST['seetech_product_meta_nonce'] ) ), 'seetech_product_meta' )
		|| ( defined( 'DOING_AUTOSAVE' ) && DOING_AUTOSAVE )
		|| ! current_user_can( 'edit_post', $post_id )
	) {
		return;
	}

	foreach ( array( '_seetech_sku', '_seetech_price', '_seetech_old_price', '_seetech_short_highlights', '_seetech_gallery_ids', '_seetech_stock_status' ) as $key ) {
		if ( isset( $_POST[ $key ] ) ) {
			update_post_meta( $post_id, $key, sanitize_text_field( wp_unslash( $_POST[ $key ] ) ) );
		}
	}
	foreach ( array( '_seetech_specs_json', '_seetech_pdfs_json' ) as $json_key ) {
		if ( isset( $_POST[ $json_key ] ) ) {
			update_post_meta( $post_id, $json_key, wp_unslash( $_POST[ $json_key ] ) );
		}
	}

	update_post_meta( $post_id, '_seetech_contact_price', isset( $_POST['_seetech_contact_price'] ) ? '1' : '' );
	update_post_meta( $post_id, '_seetech_is_featured', isset( $_POST['_seetech_is_featured'] ) ? '1' : '' );
}
add_action( 'save_post_seetech_product', 'seetech_core_save_product_meta' );

/**
 * 4. B2B Multi-Item RFQ Storage, Honeypot, Deduplication & Email Dispatch.
 */
function seetech_core_generate_rfq_number() {
	global $wpdb;
	$table  = $wpdb->prefix . 'seetech_rfqs';
	$prefix = 'RFQ-' . gmdate( 'Ym' ) . '-';
	$count  = (int) $wpdb->get_var(
		$wpdb->prepare( "SELECT COUNT(*) FROM {$table} WHERE rfq_number LIKE %s", $prefix . '%' )
	);
	return sprintf( '%s%04d', $prefix, $count + 1 );
}

function seetech_core_send_rfq_emails( $row ) {
	$to_staff = get_option( 'seetech_sales_email', get_option( 'admin_email' ) );
	$items    = json_decode( (string) $row->items_json, true );
	$lines    = array();
	if ( is_array( $items ) ) {
		foreach ( $items as $it ) {
			$lines[] = sprintf( '- %s (Model: %s) x %d', $it['product_name'] ?? '', $it['model'] ?? '', (int) ( $it['quantity'] ?? 1 ) );
		}
	}
	$items_text = ! empty( $lines ) ? implode( "\n", $lines ) : '(Liên hệ tổng quát)';

	$subject_staff = sprintf( '[NEW RFQ] %s - %s', $row->rfq_number, $row->company ?: $row->name );
	$body_staff    = "Mã yêu cầu: {$row->rfq_number}\nCông ty: {$row->company}\nNgười liên hệ: {$row->name}\nEmail: {$row->email}\nSĐT: {$row->phone}\n\nThiết bị yêu cầu:\n{$items_text}\n\nGhi chú:\n{$row->message}\n";
	$sent_staff    = @wp_mail( $to_staff, $subject_staff, $body_staff );

	if ( is_email( $row->email ) ) {
		$subject_cust = sprintf( '[SEETECH] Xác nhận yêu cầu báo giá #%s', $row->rfq_number );
		$body_cust    = "Kính gửi {$row->name},\n\nSEETECH đã tiếp nhận yêu cầu báo giá #{$row->rfq_number}.\nĐội ngũ kỹ sư của chúng tôi sẽ liên hệ báo giá trong 24 giờ làm việc.\n\nDanh sách thiết bị:\n{$items_text}\n\nTrân trọng,\nSEETECH Broadcast & Pro AV Solutions (0937 668 993)";
		@wp_mail( $row->email, $subject_cust, $body_cust );
	}
	return (bool) $sent_staff;
}

function seetech_core_create_rfq_record( array $payload ) {
	global $wpdb;
	$table = $wpdb->prefix . 'seetech_rfqs';

	// Silent honeypot drop for spam bots
	if ( ! empty( $payload['website_hp'] ) ) {
		return array(
			'success'    => true,
			'rfq_number' => 'RFQ-RECEIVED',
			'message'    => 'Yêu cầu báo giá của Quý khách đã được tiếp nhận.',
		);
	}

	$company = sanitize_text_field( (string) ( $payload['company_name'] ?? '' ) );
	$name    = sanitize_text_field( (string) ( $payload['contact_person'] ?? '' ) );
	$email   = sanitize_email( (string) ( $payload['email'] ?? '' ) );
	$phone   = sanitize_text_field( (string) ( $payload['phone'] ?? '' ) );
	$address = sanitize_text_field( (string) ( $payload['address'] ?? '' ) );
	$notes   = sanitize_textarea_field( (string) ( $payload['customer_notes'] ?? '' ) );
	$items   = is_array( $payload['items'] ?? null ) ? $payload['items'] : array();

	if ( strlen( $name ) < 2 || ! is_email( $email ) ) {
		return new WP_Error( 'invalid_rfq', 'Vui lòng nhập đầy đủ Tên người liên hệ và Email hợp lệ.', array( 'status' => 422 ) );
	}

	$clean_items = array();
	foreach ( $items as $it ) {
		if ( ! is_array( $it ) || empty( $it['product_name'] ) ) {
			continue;
		}
		$clean_items[] = array(
			'slug'         => sanitize_title( (string) ( $it['slug'] ?? '' ) ),
			'product_name' => sanitize_text_field( (string) $it['product_name'] ),
			'model'        => sanitize_text_field( (string) ( $it['model'] ?? '' ) ),
			'quantity'     => max( 1, min( 9999, (int) ( $it['quantity'] ?? 1 ) ) ),
		);
	}

	// 5-minute duplicate guard
	$dedup_key = 'seetech_rfq_dedup_' . md5( strtolower( $email ) . '|' . strtolower( $company ) . '|' . wp_json_encode( $clean_items ) );
	$existing  = get_transient( $dedup_key );
	if ( $existing ) {
		return array(
			'success'      => true,
			'rfq_number'   => $existing,
			'deduplicated' => true,
			'message'      => 'Yêu cầu báo giá của Quý khách đã được ghi nhận.',
		);
	}

	$rfq_number = seetech_core_generate_rfq_number();
	$ip         = sanitize_text_field( (string) ( $_SERVER['REMOTE_ADDR'] ?? '' ) );
	$inserted   = $wpdb->insert(
		$table,
		array(
			'rfq_number'  => $rfq_number,
			'created_at'  => current_time( 'mysql', true ),
			'name'        => $name,
			'email'       => $email,
			'phone'       => $phone,
			'company'     => $company,
			'address'     => $address,
			'message'     => $notes,
			'items_json'  => wp_json_encode( $clean_items, JSON_UNESCAPED_UNICODE ),
			'items_count' => count( $clean_items ),
			'status'      => 'NEW',
			'mail_status' => 'PENDING',
			'source_ip'   => $ip,
		),
		array( '%s', '%s', '%s', '%s', '%s', '%s', '%s', '%s', '%s', '%d', '%s', '%s', '%s' )
	);

	if ( false === $inserted ) {
		return new WP_Error( 'db_error', 'Không lưu được dữ liệu báo giá.', array( 'status' => 500 ) );
	}

	$row_id = (int) $wpdb->insert_id;
	$row    = $wpdb->get_row( $wpdb->prepare( "SELECT * FROM {$table} WHERE id = %d", $row_id ) );
	$sent   = $row ? seetech_core_send_rfq_emails( $row ) : false;
	$wpdb->update( $table, array( 'mail_status' => $sent ? 'SENT' : 'PENDING_SMTP' ), array( 'id' => $row_id ), array( '%s' ), array( '%d' ) );

	set_transient( $dedup_key, $rfq_number, 5 * MINUTE_IN_SECONDS );

	return array(
		'success'      => true,
		'rfq_number'   => $rfq_number,
		'deduplicated' => false,
		'message'      => 'Yêu cầu báo giá #' . $rfq_number . ' đã được tiếp nhận thành công. Đội ngũ kỹ sư Seetech sẽ liên hệ trong vòng 24 giờ làm việc.',
	);
}

/**
 * Register Public REST API Endpoint for RFQ Basket Drawer: POST /wp-json/seetech/v1/rfq
 */
add_action(
	'rest_api_init',
	function () {
		register_rest_route(
			'seetech/v1',
			'/rfq',
			array(
				'methods'             => 'POST',
				'permission_callback' => '__return_true',
				'callback'            => function ( WP_REST_Request $request ) {
					$params = $request->get_json_params() ?: $request->get_params();
					$res    = seetech_core_create_rfq_record( (array) $params );
					if ( is_wp_error( $res ) ) {
						return new WP_REST_Response( array( 'success' => false, 'message' => $res->get_error_message() ), 422 );
					}
					return new WP_REST_Response( $res, 201 );
				},
			)
		);
	}
);

/**
 * Contact Page Shortcode [seetech_rfq] + Traditional Form POST Fallback.
 */
function seetech_core_rfq_shortcode() {
	ob_start();
	$status_flag = isset( $_GET['rfq'] ) ? sanitize_text_field( wp_unslash( $_GET['rfq'] ) ) : '';
	if ( 'sent' === $status_flag || 'stored' === $status_flag ) {
		echo '<div style="padding:12px 16px;background:#ecfdf5;border:1px solid #34d399;color:#065f46;margin-bottom:16px;font-weight:700;">Yêu cầu báo giá của Quý khách đã được tiếp nhận thành công! Kỹ sư SEETECH sẽ liên hệ trong 24 giờ làm việc.</div>';
	}
	?>
	<form class="seetech-rfq-form" method="post" action="<?php echo esc_url( admin_url( 'admin-post.php' ) ); ?>">
		<input type="hidden" name="action" value="seetech_rfq">
		<?php wp_nonce_field( 'seetech_rfq', 'seetech_rfq_nonce' ); ?>
		<input type="text" name="website_hp" value="" style="display:none !important;" tabindex="-1" autocomplete="off">
		<label>Tên Công ty / Đài Truyền hình *<input required name="company" type="text"></label>
		<label>Người liên hệ *<input required name="name" type="text"></label>
		<label>Email *<input required name="email" type="email"></label>
		<label>Số điện thoại *<input required name="phone" type="tel"></label>
		<label>Nhu cầu thiết bị / Dự án *<textarea required name="message" rows="5"></textarea></label>
		<button type="submit">Gửi Yêu Cầu Báo Giá</button>
	</form>
	<?php
	return ob_get_clean();
}
add_shortcode( 'seetech_rfq', 'seetech_core_rfq_shortcode' );

function seetech_core_handle_rfq_form_post() {
	if ( ! isset( $_POST['seetech_rfq_nonce'] ) || ! wp_verify_nonce( sanitize_text_field( wp_unslash( $_POST['seetech_rfq_nonce'] ) ), 'seetech_rfq' ) ) {
		wp_die( 'Invalid request.', 403 );
	}
	$res = seetech_core_create_rfq_record(
		array(
			'company_name'   => wp_unslash( $_POST['company'] ?? '' ),
			'contact_person' => wp_unslash( $_POST['name'] ?? '' ),
			'email'          => wp_unslash( $_POST['email'] ?? '' ),
			'phone'          => wp_unslash( $_POST['phone'] ?? '' ),
			'customer_notes' => wp_unslash( $_POST['message'] ?? '' ),
			'website_hp'     => wp_unslash( $_POST['website_hp'] ?? '' ),
		)
	);
	$flag = is_wp_error( $res ) ? 'invalid' : 'sent';
	wp_safe_redirect( add_query_arg( 'rfq', $flag, wp_get_referer() ?: home_url( '/' ) ) );
	exit;
}
add_action( 'admin_post_nopriv_seetech_rfq', 'seetech_core_handle_rfq_form_post' );
add_action( 'admin_post_seetech_rfq', 'seetech_core_handle_rfq_form_post' );

/**
 * 5. SEO 301 Redirect Engine (110 Legacy Web30s URLs + /vi/ fallback).
 */
function seetech_core_handle_legacy_redirects() {
	if ( is_admin() ) {
		return;
	}
	$req_uri = (string) parse_url( (string) ( $_SERVER['REQUEST_URI'] ?? '/' ), PHP_URL_PATH );
	$clean   = '/' . trim( $req_uri, '/' );
	if ( '/' === $clean ) {
		return;
	}

	global $wpdb;
	$table = $wpdb->prefix . 'seetech_redirects';
	$row   = $wpdb->get_row( $wpdb->prepare( "SELECT id, target_path, http_code FROM {$table} WHERE source_path = %s LIMIT 1", $clean ) );
	if ( $row ) {
		$target_path = '/' . trim( (string) $row->target_path, '/' );
		if ( '/' === $target_path || $target_path === $clean ) {
			return;
		}
		$wpdb->query( $wpdb->prepare( "UPDATE {$table} SET hits = hits + 1 WHERE id = %d", $row->id ) );
		wp_redirect( home_url( $target_path ), (int) $row->http_code ?: 301 );
		exit;
	}

	if ( is_404() ) {
		// Graceful fallback for old /vi/ or /en/ URLs pointing to WP routes
		if ( preg_match( '#^/(?:vi|en)/categories/([^/]+)/?$#', $req_uri, $m ) ) {
			wp_redirect( home_url( '/product-category/' . sanitize_title( $m[1] ) . '/' ), 301 );
			exit;
		}
		if ( preg_match( '#^/(?:vi|en)/(products|news)/?(.*)$#', $req_uri, $m ) ) {
			wp_redirect( home_url( '/' . $m[1] . '/' . ltrim( $m[2], '/' ) ), 301 );
			exit;
		}
	}
}
add_action( 'template_redirect', 'seetech_core_handle_legacy_redirects', 1 );

/**
 * 6. JSON-LD SEO Schema (Organization, Product, BreadcrumbList, TechArticle).
 */
function seetech_core_inject_json_ld() {
	if ( is_front_page() ) {
		$schema = array(
			'@context'  => 'https://schema.org',
			'@type'     => 'Organization',
			'name'      => 'Công Ty TNHH Công Nghệ Điện - Điện Tử Sài Gòn (SEETECH)',
			'url'       => home_url( '/' ),
			'email'     => 'support@seetech.com.vn',
			'telephone' => '+84937668993',
		);
		echo '<script type="application/ld+json">' . wp_json_encode( $schema, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES ) . "</script>\n";
	} elseif ( is_singular( 'seetech_product' ) ) {
		$pid    = get_the_ID();
		$brands = wp_get_post_terms( $pid, 'seetech_brand', array( 'fields' => 'names' ) );
		$price  = get_post_meta( $pid, '_seetech_price', true );
		$schema = array(
			'@context'    => 'https://schema.org',
			'@type'       => 'Product',
			'name'        => get_the_title(),
			'sku'         => get_post_meta( $pid, '_seetech_sku', true ),
			'brand'       => array( '@type' => 'Brand', 'name' => ! empty( $brands ) ? $brands[0] : 'SEETECH' ),
			'description' => wp_strip_all_tags( get_the_excerpt() ),
			'offers'      => array(
				'@type'         => 'Offer',
				'priceCurrency' => 'VND',
				'price'         => $price ?: '0',
				'availability'  => 'https://schema.org/InStock',
			),
		);
		echo '<script type="application/ld+json">' . wp_json_encode( $schema, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES ) . "</script>\n";
	} elseif ( is_singular( 'seetech_article' ) ) {
		$schema = array(
			'@context'      => 'https://schema.org',
			'@type'         => 'TechArticle',
			'headline'      => get_the_title(),
			'datePublished' => get_the_date( 'c' ),
			'publisher'     => array( '@type' => 'Organization', 'name' => 'SEETECH Co., Ltd.' ),
		);
		echo '<script type="application/ld+json">' . wp_json_encode( $schema, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES ) . "</script>\n";
	}
}
add_action( 'wp_head', 'seetech_core_inject_json_ld' );

/**
 * 7. Built-in WordPress Security Hardening (Zero Paid Plugins).
 */
add_filter( 'xmlrpc_enabled', '__return_false' );
remove_action( 'wp_head', 'wp_generator' );

add_filter(
	'rest_endpoints',
	function ( $endpoints ) {
		if ( ! is_user_logged_in() ) {
			unset( $endpoints['/wp/v2/users'], $endpoints['/wp/v2/users/(?P<id>[\d]+)'] );
		}
		return $endpoints;
	}
);

add_action(
	'template_redirect',
	function () {
		if ( ! is_admin() && isset( $_GET['author'] ) ) {
			wp_safe_redirect( home_url( '/' ), 301 );
			exit;
		}
	}
);

add_filter(
	'authenticate',
	function ( $user, $username, $password ) {
		$ip  = md5( (string) ( $_SERVER['REMOTE_ADDR'] ?? '0.0.0.0' ) );
		$key = 'seetech_login_lock_' . $ip;
		if ( get_transient( $key ) ) {
			return new WP_Error( 'too_many_retries', 'Quá nhiều lần đăng nhập sai. Vui lòng thử lại sau 15 phút.' );
		}
		return $user;
	},
	30,
	3
);

add_action(
	'wp_login_failed',
	function () {
		$ip   = md5( (string) ( $_SERVER['REMOTE_ADDR'] ?? '0.0.0.0' ) );
		$cnt  = (int) get_transient( 'seetech_login_fail_' . $ip ) + 1;
		set_transient( 'seetech_login_fail_' . $ip, $cnt, 15 * MINUTE_IN_SECONDS );
		if ( $cnt >= 5 ) {
			set_transient( 'seetech_login_lock_' . $ip, 1, 15 * MINUTE_IN_SECONDS );
		}
	}
);

/**
 * 8. Optional Gemini AI Draft Generator (uses free Gemini API tier if configured; heuristic fallback otherwise).
 */
function seetech_core_ai_create_draft_product( $raw_notes, $brand_hint = '' ) {
	if ( ! trim( $raw_notes ) ) {
		return array( 'error' => 'Vui lòng dán nội dung thông số.' );
	}
	$gemini_key = trim( (string) get_option( 'seetech_gemini_api_key', '' ) );
	$title      = ( $brand_hint ? $brand_hint . ' ' : '' ) . 'Thiết bị Broadcast Mới (AI Draft)';
	$model      = 'NEW-MODEL';
	$specs      = array();

	if ( $gemini_key ) {
		$prompt = "Extract structured product draft from broadcast equipment text below. Return strict JSON: {\"title\": str, \"model\": str, \"short_highlights\": str, \"spec_rows\": [[key, value]]}.\nBrand: {$brand_hint}\nText:\n" . substr( $raw_notes, 0, 12000 );
		$resp   = wp_remote_post(
			'https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key=' . rawurlencode( $gemini_key ),
			array(
				'timeout' => 25,
				'headers' => array( 'Content-Type' => 'application/json' ),
				'body'    => wp_json_encode(
					array(
						'contents'         => array( array( 'parts' => array( array( 'text' => $prompt ) ) ) ),
						'generationConfig' => array( 'temperature' => 0.1, 'responseMimeType' => 'application/json' ),
					)
				),
			)
		);
		if ( ! is_wp_error( $resp ) && 200 === wp_remote_retrieve_response_code( $resp ) ) {
			$body = json_decode( wp_remote_retrieve_body( $resp ), true );
			$txt  = $body['candidates'][0]['content']['parts'][0]['text'] ?? '';
			$data = json_decode( $txt, true );
			if ( is_array( $data ) ) {
				$title = sanitize_text_field( $data['title'] ?? $title );
				$model = sanitize_text_field( $data['model'] ?? $model );
				if ( ! empty( $data['spec_rows'] ) && is_array( $data['spec_rows'] ) ) {
					$specs[] = $data['spec_rows'];
				}
			}
		}
	}

	if ( empty( $specs ) ) {
		$rows = array();
		foreach ( preg_split( '/\r?\n/', $raw_notes ) as $line ) {
			if ( preg_match( '/^([^:|]{2,60})\s*[:|]\s*(.+)$/', trim( $line ), $m ) ) {
				$rows[] = array( sanitize_text_field( $m[1] ), sanitize_text_field( $m[2] ) );
			}
		}
		if ( ! empty( $rows ) ) {
			$specs[] = $rows;
		}
	}

	$post_id = wp_insert_post(
		array(
			'post_type'    => 'seetech_product',
			'post_status'  => 'draft',
			'post_title'   => $title,
			'post_content' => '<p>' . nl2br( esc_html( $raw_notes ) ) . '</p>',
		),
		true
	);
	if ( is_wp_error( $post_id ) ) {
		return array( 'error' => $post_id->get_error_message() );
	}
	update_post_meta( $post_id, '_seetech_sku', $model );
	update_post_meta( $post_id, '_seetech_contact_price', '1' );
	update_post_meta( $post_id, '_seetech_specs_json', wp_json_encode( $specs, JSON_UNESCAPED_UNICODE ) );

	return array(
		'post_id'  => $post_id,
		'title'    => $title,
		'edit_url' => get_edit_post_link( $post_id, 'raw' ),
	);
}
