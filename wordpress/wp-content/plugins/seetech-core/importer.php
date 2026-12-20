<?php
defined( 'ABSPATH' ) || exit;

/**
 * Locate bundled normalized_database_seed.json (prefer self-contained plugin data/, fallback to /legacy_backup).
 */
function seetech_core_find_seed_path() {
	$candidates = array(
		__DIR__ . '/data/normalized_database_seed.json',
		'/legacy_backup/exports/normalized_database_seed.json',
	);
	foreach ( $candidates as $path ) {
		if ( is_readable( $path ) ) {
			return $path;
		}
	}
	return null;
}

/**
 * Locate local legacy image file by URL/path across bundled plugin media/ or mounted /legacy_backup.
 */
function seetech_core_find_media_source( $url_or_path ) {
	$path = (string) parse_url( (string) $url_or_path, PHP_URL_PATH );
	$path = ltrim( rawurldecode( $path ), '/' );
	if ( ! $path ) {
		return null;
	}
	$candidates = array(
		__DIR__ . '/data/media/' . $path,
		'/legacy_backup/media/seetech_site/' . $path,
	);
	if ( str_starts_with( $path, 'datafiles/' ) ) {
		$relative_media_path = substr( $path, strlen( 'datafiles/' ) );
		$candidates[] = __DIR__ . '/data/media/' . $relative_media_path;
		$candidates[] = '/legacy_backup/media/seetech_site/' . $relative_media_path;
	}
	foreach ( $candidates as $src ) {
		if ( is_readable( $src ) && is_file( $src ) ) {
			return $src;
		}
	}
	return null;
}

/**
 * Rewrite legacy HTML image paths to imported WordPress Media Library URLs and drop broken .pdf <img> tags.
 */
function seetech_core_rewrite_legacy_html( $html, &$media_url_cache = array() ) {
	if ( ! $html ) {
		return '';
	}
	// Drop broken Web30s CKEditor <img src="...pdf"> or missing 01.bmp / 02.bmp
	$html = preg_replace(
		'/<img\b[^>]*\bsrc\s*=\s*["\']([^"\']*(?:\.pdf|\/images\/0[12]\.bmp)[^"\']*)["\'][^>]*>/i',
		'',
		$html
	);

	$html = preg_replace_callback(
		'/(\bsrc\s*=\s*["\'])((?:https?:\/\/(?:www\.)?seetech\.com\.vn)?\/datafiles\/[^"\']+)(["\'])/i',
		function ( $matches ) use ( &$media_url_cache ) {
			$raw_url = $matches[2];
			$clean   = rawurldecode( strtok( $raw_url, '?' ) );
			if ( isset( $media_url_cache[ $clean ] ) ) {
				return $matches[1] . esc_url( $media_url_cache[ $clean ] ) . $matches[3];
			}
			$att_id = seetech_core_sideload_local_image( $raw_url, 0 );
			if ( $att_id ) {
				$wp_url = wp_get_attachment_url( $att_id );
				if ( $wp_url ) {
					$media_url_cache[ $clean ] = $wp_url;
					return $matches[1] . esc_url( $wp_url ) . $matches[3];
				}
			}
			return $matches[0];
		},
		$html
	);

	return (string) $html;
}

/**
 * Sideload a local image once (deduplicating by _seetech_legacy_path meta) and return attachment ID.
 */
function seetech_core_sideload_local_image( $url_or_path, $post_id = 0 ) {
	$clean_path = ltrim( rawurldecode( (string) parse_url( (string) $url_or_path, PHP_URL_PATH ) ), '/' );
	if ( ! $clean_path || ! preg_match( '/\.(png|jpe?g|webp|gif|bmp)$/i', $clean_path ) ) {
		return 0;
	}

	// Reuse existing attachment if already imported
	$existing = get_posts(
		array(
			'post_type'      => 'attachment',
			'post_status'    => 'any',
			'posts_per_page' => 1,
			'fields'         => 'ids',
			'meta_key'       => '_seetech_legacy_path',
			'meta_value'     => $clean_path,
		)
	);
	if ( ! empty( $existing ) ) {
		return (int) $existing[0];
	}

	$source = seetech_core_find_media_source( $clean_path );
	if ( ! $source ) {
		return 0;
	}

	require_once ABSPATH . 'wp-admin/includes/media.php';
	require_once ABSPATH . 'wp-admin/includes/file.php';
	require_once ABSPATH . 'wp-admin/includes/image.php';

	$temp_file = wp_tempnam( basename( $source ) );
	if ( ! $temp_file || ! @copy( $source, $temp_file ) ) {
		return 0;
	}

	$file_array = array(
		'name'     => sanitize_file_name( basename( $source ) ),
		'tmp_name' => $temp_file,
	);
	$attachment_id = media_handle_sideload( $file_array, $post_id );
	@unlink( $temp_file );

	if ( is_wp_error( $attachment_id ) ) {
		return 0;
	}
	update_post_meta( $attachment_id, '_seetech_legacy_path', $clean_path );
	return (int) $attachment_id;
}

/**
 * Translate v2 normalized redirect targets to WordPress permalinks.
 */
function seetech_core_map_wp_redirect_target( $raw_target ) {
	$t = trim( (string) $raw_target );
	if ( preg_match( '#^/vi/categories/(.+)$#', $t, $m ) ) {
		return '/product-category/' . ltrim( $m[1], '/' ) . '/';
	}
	if ( preg_match( '#^/vi/products/(.+)$#', $t, $m ) ) {
		return '/products/' . ltrim( $m[1], '/' ) . '/';
	}
	if ( preg_match( '#^/vi/news/(.+)$#', $t, $m ) ) {
		return '/news/' . ltrim( $m[1], '/' ) . '/';
	}
	if ( preg_match( '#^/vi/pages/(.+)$#', $t, $m ) ) {
		return '/' . sanitize_title( $m[1] ) . '/';
	}
	return $t ?: '/';
}

/**
 * Import 18 categories, 13 brands, 64 products (+ 313 gallery images & specs), 7 news, 11 static pages, and 110 301 redirects.
 */
function seetech_core_import_legacy( $overwrite = false ) {
	@set_time_limit( 0 );

	$seed_path = seetech_core_find_seed_path();
	if ( ! $seed_path ) {
		$msg = 'Normalized seed JSON not found inside seetech-core/data/.';
		if ( defined( 'WP_CLI' ) && WP_CLI ) {
			WP_CLI::warning( $msg );
		}
		return array( 'error' => $msg );
	}

	$seed = json_decode( file_get_contents( $seed_path ), true );
	if ( ! is_array( $seed ) ) {
		return array( 'error' => 'Invalid JSON in seed file.' );
	}

	// Ensure rewrite tables and custom tables exist
	seetech_core_create_tables();

	// 1. Hierarchical Categories
	$category_ids = array();
	foreach ( (array) ( $seed['categories'] ?? array() ) as $category ) {
		$slug = sanitize_title( (string) ( $category['slug'] ?? '' ) );
		if ( ! $slug ) {
			continue;
		}
		$term = term_exists( $slug, 'seetech_category' );
		if ( ! $term ) {
			$parent_id   = 0;
			$parent_slug = sanitize_title( (string) ( $category['parent_slug'] ?? '' ) );
			if ( $parent_slug && isset( $category_ids[ $parent_slug ] ) ) {
				$parent_id = $category_ids[ $parent_slug ];
			}
			$term = wp_insert_term(
				(string) ( $category['name_vi'] ?? $slug ),
				'seetech_category',
				array(
					'slug'   => $slug,
					'parent' => $parent_id,
				)
			);
		}
		if ( ! is_wp_error( $term ) ) {
			$term_id                  = (int) ( is_array( $term ) ? $term['term_id'] : $term );
			$category_ids[ $slug ]    = $term_id;
			update_term_meta( $term_id, '_seetech_name_en', (string) ( $category['name_en'] ?? '' ) );
			update_term_meta( $term_id, '_seetech_sort_order', (int) ( $category['sort_order'] ?? 0 ) );
		}
	}

	// 2. Brands
	foreach ( (array) ( $seed['brands'] ?? array() ) as $brand ) {
		$slug = sanitize_title( (string) ( $brand['slug'] ?? '' ) );
		if ( $slug && ! term_exists( $slug, 'seetech_brand' ) ) {
			$t = wp_insert_term( (string) ( $brand['name'] ?? $slug ), 'seetech_brand', array( 'slug' => $slug ) );
			if ( ! is_wp_error( $t ) && ! empty( $brand['is_featured'] ) ) {
				update_term_meta( (int) $t['term_id'], '_seetech_featured', '1' );
			}
		}
	}

	$counts = array(
		'products'  => 0,
		'images'    => 0,
		'articles'  => 0,
		'pages'     => 0,
		'redirects' => 0,
	);
	$media_cache = array();

	// 3. Products + Multi-Image Galleries + Spec Tables + PDFs
	foreach ( (array) ( $seed['products'] ?? array() ) as $idx => $product ) {
		$slug          = sanitize_title( (string) ( $product['slug'] ?? '' ) );
		$existing_post = $slug ? get_page_by_path( $slug, OBJECT, 'seetech_product' ) : null;
		if ( ! $slug || ( $existing_post && ! $overwrite ) ) {
			continue;
		}

		$desc_html  = seetech_core_rewrite_legacy_html( (string) ( $product['description_html'] ?? '' ), $media_cache );
		$pdfs       = array();
		foreach ( (array) ( $product['pdf_documents'] ?? array() ) as $doc ) {
			$pdfs[] = array(
				'title' => (string) ( $doc['title_vi'] ?? $doc['title_en'] ?? 'Datasheet' ),
				'url'   => (string) ( $doc['legacy_url'] ?? '' ),
			);
		}
		$specs_json = wp_json_encode( $product['spec_tables'] ?? array(), JSON_UNESCAPED_UNICODE );
		$pdfs_json  = wp_json_encode( $pdfs, JSON_UNESCAPED_UNICODE );
		$is_feat    = $idx < 8 ? '1' : '';

		$post_args = array(
			'post_type'    => 'seetech_product',
			'post_status'  => 'publish',
			'post_name'    => $slug,
			'post_title'   => (string) ( $product['title'] ?? $slug ),
			'post_content' => $desc_html,
			'post_excerpt' => (string) ( $product['short_highlights'] ?? '' ),
			'menu_order'   => $idx,
		);
		if ( $existing_post ) {
			$post_args['ID'] = $existing_post->ID;
			$post_id         = wp_update_post( $post_args, true );
		} else {
			$post_id = wp_insert_post( $post_args, true );
		}
		if ( is_wp_error( $post_id ) ) {
			continue;
		}

		update_post_meta( $post_id, '_seetech_sku', (string) ( $product['model'] ?? '' ) );
		update_post_meta( $post_id, '_seetech_price', (string) ( $product['price_vnd'] ?? '' ) );
		update_post_meta( $post_id, '_seetech_old_price', (string) ( $product['old_price_vnd'] ?? '' ) );
		update_post_meta( $post_id, '_seetech_short_highlights', (string) ( $product['short_highlights'] ?? '' ) );
		update_post_meta( $post_id, '_seetech_contact_price', ! empty( $product['is_contact_price'] ) ? '1' : '' );
		update_post_meta( $post_id, '_seetech_stock_status', (string) ( $product['stock_status'] ?? 'IN_STOCK' ) );
		update_post_meta( $post_id, '_seetech_is_featured', $is_feat );
		update_post_meta( $post_id, '_seetech_specs_json', $specs_json ?: '[]' );
		update_post_meta( $post_id, '_seetech_pdfs_json', $pdfs_json ?: '[]' );

		$cat_slugs = array_values(
			array_unique(
				array_filter(
					array_merge(
						array( sanitize_title( (string) ( $product['primary_category_slug'] ?? '' ) ) ),
						array_map( 'sanitize_title', (array) ( $product['secondary_category_slugs'] ?? array() ) )
					)
				)
			)
		);
		wp_set_object_terms( $post_id, $cat_slugs, 'seetech_category' );

		if ( ! empty( $product['brand_slug'] ) ) {
			wp_set_object_terms( $post_id, sanitize_title( (string) $product['brand_slug'] ), 'seetech_brand' );
		}

		$gallery_ids = array();
		foreach ( (array) ( $product['gallery_images'] ?? array() ) as $g_url ) {
			$att_id = seetech_core_sideload_local_image( $g_url, $post_id );
			if ( $att_id ) {
				$gallery_ids[] = $att_id;
				$counts['images']++;
			}
		}
		if ( ! empty( $gallery_ids ) ) {
			set_post_thumbnail( $post_id, $gallery_ids[0] );
			update_post_meta( $post_id, '_seetech_gallery_ids', implode( ',', $gallery_ids ) );
		}

		$counts['products']++;
	}

	// 4. News Articles
	foreach ( (array) ( $seed['articles'] ?? array() ) as $article ) {
		$slug = sanitize_title( (string) ( $article['slug'] ?? '' ) );
		if ( ! $slug || ( get_page_by_path( $slug, OBJECT, 'seetech_article' ) && ! $overwrite ) ) {
			continue;
		}
		$ts   = ! empty( $article['published_date'] ) ? strtotime( (string) $article['published_date'] ) : false;
		$date = $ts ? gmdate( 'Y-m-d H:i:s', $ts ) : current_time( 'mysql', true );
		$html = seetech_core_rewrite_legacy_html( (string) ( $article['content_html'] ?? '' ), $media_cache );
		$aid  = wp_insert_post(
			array(
				'post_type'    => 'seetech_article',
				'post_status'  => 'publish',
				'post_name'    => $slug,
				'post_title'   => (string) ( $article['title'] ?? $slug ),
				'post_content' => $html,
				'post_excerpt' => (string) ( $article['content_text'] ?? '' ),
				'post_date'    => $date,
			),
			true
		);
		if ( ! is_wp_error( $aid ) ) {
			$counts['articles']++;
		}
	}

	// 5. Static Pages + Normalized Helper Pages (about, services, contact, careers)
	$alias_pages = array(
		'Gioi-thieu-1512611949-8441230' => 'gioi-thieu',
		'Dich-vu-1512611949-6174574'    => 'dich-vu',
		'Tuyen-dung-1512611949-2515918' => 'tuyen-dung',
		'https-seetech-com-vn-contact'  => 'contact',
	);
	foreach ( (array) ( $seed['static_pages'] ?? array() ) as $page ) {
		$raw_slug = (string) ( $page['slug'] ?? '' );
		$slug     = sanitize_title( $raw_slug );
		if ( ! $slug || get_page_by_path( $slug, OBJECT, 'page' ) ) {
			continue;
		}
		$content_html = (string) ( $page['content_html'] ?? '' );
		if ( ! empty( $page['is_empty_or_placeholder'] ) || '' === trim( wp_strip_all_tags( $content_html ) ) ) {
			if ( 'https-seetech-com-vn-contact' === $raw_slug ) {
				$content_html = '<p>Quý khách vui lòng liên hệ Công Ty TNHH Công Nghệ Điện - Điện Tử Sài Gòn (SEETECH) qua Hotline <strong>0937 668 993 - 0938 637 063</strong> hoặc gửi yêu cầu báo giá dự án bên dưới:</p>[seetech_rfq]';
			} else {
				$content_html = '<p>SEETECH chuyên cung cấp thiết bị truyền hình Broadcast, giải pháp Livestream 4K/12G-SDI, NDI &amp; SMPTE ST 2110 chính hãng tại Việt Nam (Lumantek, Canon, Sony, Libec, BirdDog, Ross Video).</p>';
			}
		}
		$pid = wp_insert_post(
			array(
				'post_type'    => 'page',
				'post_status'  => 'publish',
				'post_name'    => $slug,
				'post_title'   => (string) ( $page['title'] ?? $slug ),
				'post_content' => $content_html,
				'post_excerpt' => (string) ( $page['content_text'] ?? '' ),
			),
			true
		);
		if ( ! is_wp_error( $pid ) ) {
			$counts['pages']++;
		}
	}

	// Ensure clean /contact/ page exists for direct links
	if ( ! get_page_by_path( 'contact', OBJECT, 'page' ) ) {
		wp_insert_post(
			array(
				'post_type'    => 'page',
				'post_status'  => 'publish',
				'post_name'    => 'contact',
				'post_title'   => 'Liên hệ & Yêu cầu Báo giá',
				'post_content' => '<p>Đội ngũ kỹ sư SEETECH hỗ trợ tư vấn cấu hình Broadcast/Pro-AV và lập báo giá dự án trong 24 giờ làm việc.</p>[seetech_rfq]',
			)
		);
		$counts['pages']++;
	}

	// 6. 110 SEO 301 Redirects
	global $wpdb;
	$redir_table = $wpdb->prefix . 'seetech_redirects';
	foreach ( (array) ( $seed['redirects'] ?? array() ) as $r ) {
		$src = '/' . ltrim( (string) ( $r['source_path'] ?? '' ), '/' );
		if ( '/' === $src || '' === $src ) {
			continue;
		}
		$tgt = seetech_core_map_wp_redirect_target( $r['target_path'] ?? '/' );
		$res = $wpdb->query(
			$wpdb->prepare(
				"INSERT IGNORE INTO {$redir_table} (source_path, target_path, http_code) VALUES (%s, %s, %d)",
				$src,
				$tgt,
				301
			)
		);
		if ( $res ) {
			$counts['redirects']++;
		}
	}

	seetech_core_create_primary_menu( $alias_pages );
	flush_rewrite_rules();

	if ( defined( 'WP_CLI' ) && WP_CLI ) {
		WP_CLI::success(
			sprintf(
				'Imported %d products (%d images), %d articles, %d pages, %d redirects.',
				$counts['products'],
				$counts['images'],
				$counts['articles'],
				$counts['pages'],
				$counts['redirects']
			)
		);
	}
	return $counts;
}

function seetech_core_create_primary_menu( $alias_pages = array() ) {
	$menu    = wp_get_nav_menu_object( 'SEETECH Primary' );
	$menu_id = $menu ? $menu->term_id : wp_create_nav_menu( 'SEETECH Primary' );
	if ( is_wp_error( $menu_id ) ) {
		return;
	}

	if ( empty( wp_get_nav_menu_items( $menu_id ) ) ) {
		$items = array(
			'TRANG CHỦ' => home_url( '/' ),
		);
		$about_page = get_page_by_path( sanitize_title( 'Gioi-thieu-1512611949-8441230' ), OBJECT, 'page' );
		if ( $about_page ) {
			$items['GIỚI THIỆU'] = get_permalink( $about_page );
		}
		$items['SẢN PHẨM'] = get_post_type_archive_link( 'seetech_product' );
		$items['TIN TỨC']  = get_post_type_archive_link( 'seetech_article' );

		$svc_page = get_page_by_path( sanitize_title( 'Dich-vu-1512611949-6174574' ), OBJECT, 'page' );
		if ( $svc_page ) {
			$items['DỊCH VỤ'] = get_permalink( $svc_page );
		}
		$hr_page = get_page_by_path( sanitize_title( 'Tuyen-dung-1512611949-2515918' ), OBJECT, 'page' );
		if ( $hr_page ) {
			$items['TUYỂN DỤNG'] = get_permalink( $hr_page );
		}
		$contact_page = get_page_by_path( 'contact', OBJECT, 'page' );
		if ( $contact_page ) {
			$items['LIÊN HỆ'] = get_permalink( $contact_page );
		}

		foreach ( $items as $title => $url ) {
			if ( ! $url ) {
				continue;
			}
			wp_update_nav_menu_item(
				$menu_id,
				0,
				array(
					'menu-item-title'  => $title,
					'menu-item-url'    => $url,
					'menu-item-status' => 'publish',
					'menu-item-type'   => 'custom',
				)
			);
		}
	}

	$locations            = get_theme_mod( 'nav_menu_locations', array() );
	$locations['primary'] = $menu_id;
	set_theme_mod( 'nav_menu_locations', $locations );
}

if ( defined( 'WP_CLI' ) && WP_CLI ) {
	WP_CLI::add_command( 'seetech import', 'seetech_core_import_legacy' );
}

/**
 * Chunked batch runner for Shared Hosting cPanel (prevents LiteSpeed/PHP 60s request timeouts).
 * Steps: 'taxonomies' -> 'products' (slices of 6) -> 'editorial' (articles, pages, 301 redirects, menu).
 */
function seetech_core_import_legacy_batch( $step, $offset = 0, $limit = 6, $overwrite = false ) {
	@set_time_limit( 180 );
	$seed_path = seetech_core_find_seed_path();
	if ( ! $seed_path ) {
		return array( 'error' => 'Normalized seed JSON not found inside seetech-core/data/.' );
	}
	$seed = json_decode( file_get_contents( $seed_path ), true );
	if ( ! is_array( $seed ) ) {
		return array( 'error' => 'Invalid JSON in seed file.' );
	}

	seetech_core_create_tables();
	$media_cache = array();

	if ( 'taxonomies' === $step ) {
		$category_ids = array();
		foreach ( (array) ( $seed['categories'] ?? array() ) as $category ) {
			$slug = sanitize_title( (string) ( $category['slug'] ?? '' ) );
			if ( ! $slug ) {
				continue;
			}
			$term = term_exists( $slug, 'seetech_category' );
			if ( ! $term ) {
				$parent_slug = sanitize_title( (string) ( $category['parent_slug'] ?? '' ) );
				$parent_id   = ( $parent_slug && isset( $category_ids[ $parent_slug ] ) ) ? $category_ids[ $parent_slug ] : 0;
				$term        = wp_insert_term( (string) ( $category['name_vi'] ?? $slug ), 'seetech_category', array( 'slug' => $slug, 'parent' => $parent_id ) );
			}
			if ( ! is_wp_error( $term ) ) {
				$category_ids[ $slug ] = (int) ( is_array( $term ) ? $term['term_id'] : $term );
			}
		}
		foreach ( (array) ( $seed['brands'] ?? array() ) as $brand ) {
			$slug = sanitize_title( (string) ( $brand['slug'] ?? '' ) );
			if ( $slug && ! term_exists( $slug, 'seetech_brand' ) ) {
				wp_insert_term( (string) ( $brand['name'] ?? $slug ), 'seetech_brand', array( 'slug' => $slug ) );
			}
		}
		$total_products = count( (array) ( $seed['products'] ?? array() ) );
		return array(
			'done'           => false,
			'next_step'      => 'products',
			'next_offset'    => 0,
			'total_products' => $total_products,
			'message'        => sprintf( 'Đã tạo danh mục & hãng. Bắt đầu nạp %d sản phẩm...', $total_products ),
		);
	}

	if ( 'products' === $step ) {
		$all_products = (array) ( $seed['products'] ?? array() );
		$total        = count( $all_products );
		$slice        = array_slice( $all_products, max( 0, (int) $offset ), max( 1, (int) $limit ), true );
		$imported     = 0;
		$images       = 0;

		foreach ( $slice as $idx => $product ) {
			$slug          = sanitize_title( (string) ( $product['slug'] ?? '' ) );
			$existing_post = $slug ? get_page_by_path( $slug, OBJECT, 'seetech_product' ) : null;
			if ( ! $slug || ( $existing_post && ! $overwrite ) ) {
				continue;
			}
			$desc_html = seetech_core_rewrite_legacy_html( (string) ( $product['description_html'] ?? '' ), $media_cache );
			$pdfs      = array();
			foreach ( (array) ( $product['pdf_documents'] ?? array() ) as $doc ) {
				$pdfs[] = array( 'title' => (string) ( $doc['title_vi'] ?? $doc['title_en'] ?? 'Datasheet' ), 'url' => (string) ( $doc['legacy_url'] ?? '' ) );
			}
			$post_args = array(
				'post_type'    => 'seetech_product',
				'post_status'  => 'publish',
				'post_name'    => $slug,
				'post_title'   => (string) ( $product['title'] ?? $slug ),
				'post_content' => $desc_html,
				'post_excerpt' => (string) ( $product['short_highlights'] ?? '' ),
				'menu_order'   => (int) $idx,
			);
			if ( $existing_post ) {
				$post_args['ID'] = $existing_post->ID;
				$post_id         = wp_update_post( $post_args, true );
			} else {
				$post_id = wp_insert_post( $post_args, true );
			}
			if ( is_wp_error( $post_id ) ) {
				continue;
			}
			update_post_meta( $post_id, '_seetech_sku', (string) ( $product['model'] ?? '' ) );
			update_post_meta( $post_id, '_seetech_price', (string) ( $product['price_vnd'] ?? '' ) );
			update_post_meta( $post_id, '_seetech_old_price', (string) ( $product['old_price_vnd'] ?? '' ) );
			update_post_meta( $post_id, '_seetech_short_highlights', (string) ( $product['short_highlights'] ?? '' ) );
			update_post_meta( $post_id, '_seetech_contact_price', ! empty( $product['is_contact_price'] ) ? '1' : '' );
			update_post_meta( $post_id, '_seetech_stock_status', (string) ( $product['stock_status'] ?? 'IN_STOCK' ) );
			update_post_meta( $post_id, '_seetech_is_featured', ( (int) $idx < 8 ) ? '1' : '' );
			update_post_meta( $post_id, '_seetech_specs_json', wp_json_encode( $product['spec_tables'] ?? array(), JSON_UNESCAPED_UNICODE ) ?: '[]' );
			update_post_meta( $post_id, '_seetech_pdfs_json', wp_json_encode( $pdfs, JSON_UNESCAPED_UNICODE ) ?: '[]' );

			$cat_slugs = array_values( array_unique( array_filter( array_merge( array( sanitize_title( (string) ( $product['primary_category_slug'] ?? '' ) ) ), array_map( 'sanitize_title', (array) ( $product['secondary_category_slugs'] ?? array() ) ) ) ) ) );
			wp_set_object_terms( $post_id, $cat_slugs, 'seetech_category' );
			if ( ! empty( $product['brand_slug'] ) ) {
				wp_set_object_terms( $post_id, sanitize_title( (string) $product['brand_slug'] ), 'seetech_brand' );
			}
			$gallery_ids = array();
			foreach ( (array) ( $product['gallery_images'] ?? array() ) as $g_url ) {
				$att_id = seetech_core_sideload_local_image( $g_url, $post_id );
				if ( $att_id ) {
					$gallery_ids[] = $att_id;
					$images++;
				}
			}
			if ( ! empty( $gallery_ids ) ) {
				set_post_thumbnail( $post_id, $gallery_ids[0] );
				update_post_meta( $post_id, '_seetech_gallery_ids', implode( ',', $gallery_ids ) );
			}
			$imported++;
		}

		$next_offset = (int) $offset + count( $slice );
		$has_more    = $next_offset < $total;
		return array(
			'done'        => false,
			'next_step'   => $has_more ? 'products' : 'editorial',
			'next_offset' => $has_more ? $next_offset : 0,
			'imported'    => $imported,
			'images'      => $images,
			'processed'   => min( $next_offset, $total ),
			'total'       => $total,
			'message'     => sprintf( 'Đang nạp sản phẩm %d / %d...', min( $next_offset, $total ), $total ),
		);
	}

	// Final step: articles, static pages, 110 301 redirects, menu, rewrite rules
	$articles = 0;
	foreach ( (array) ( $seed['articles'] ?? array() ) as $article ) {
		$slug = sanitize_title( (string) ( $article['slug'] ?? '' ) );
		if ( ! $slug || ( get_page_by_path( $slug, OBJECT, 'seetech_article' ) && ! $overwrite ) ) {
			continue;
		}
		$ts   = ! empty( $article['published_date'] ) ? strtotime( (string) $article['published_date'] ) : false;
		$date = $ts ? gmdate( 'Y-m-d H:i:s', $ts ) : current_time( 'mysql', true );
		$aid  = wp_insert_post(
			array(
				'post_type'    => 'seetech_article',
				'post_status'  => 'publish',
				'post_name'    => $slug,
				'post_title'   => (string) ( $article['title'] ?? $slug ),
				'post_content' => seetech_core_rewrite_legacy_html( (string) ( $article['content_html'] ?? '' ), $media_cache ),
				'post_excerpt' => (string) ( $article['content_text'] ?? '' ),
				'post_date'    => $date,
			),
			true
		);
		if ( ! is_wp_error( $aid ) ) {
			$articles++;
		}
	}

	$pages = 0;
	foreach ( (array) ( $seed['static_pages'] ?? array() ) as $page ) {
		$raw_slug = (string) ( $page['slug'] ?? '' );
		$slug     = sanitize_title( $raw_slug );
		if ( ! $slug || get_page_by_path( $slug, OBJECT, 'page' ) ) {
			continue;
		}
		$content_html = (string) ( $page['content_html'] ?? '' );
		if ( ! empty( $page['is_empty_or_placeholder'] ) || '' === trim( wp_strip_all_tags( $content_html ) ) ) {
			$content_html = ( 'https-seetech-com-vn-contact' === $raw_slug )
				? '<p>Liên hệ SEETECH qua Hotline <strong>0937 668 993 - 0938 637 063</strong> hoặc gửi form bên dưới:</p>[seetech_rfq]'
				: '<p>SEETECH chuyên tư vấn &amp; cung cấp thiết bị Broadcast, Livestream 4K/12G-SDI chính hãng tại Việt Nam.</p>';
		}
		$pid = wp_insert_post(
			array(
				'post_type'    => 'page',
				'post_status'  => 'publish',
				'post_name'    => $slug,
				'post_title'   => (string) ( $page['title'] ?? $slug ),
				'post_content' => $content_html,
				'post_excerpt' => (string) ( $page['content_text'] ?? '' ),
			),
			true
		);
		if ( ! is_wp_error( $pid ) ) {
			$pages++;
		}
	}
	if ( ! get_page_by_path( 'contact', OBJECT, 'page' ) ) {
		wp_insert_post( array( 'post_type' => 'page', 'post_status' => 'publish', 'post_name' => 'contact', 'post_title' => 'Liên hệ & Yêu cầu Báo giá', 'post_content' => '[seetech_rfq]' ) );
		$pages++;
	}

	global $wpdb;
	$redir_table = $wpdb->prefix . 'seetech_redirects';
	$redirects   = 0;
	foreach ( (array) ( $seed['redirects'] ?? array() ) as $r ) {
		$src = '/' . ltrim( (string) ( $r['source_path'] ?? '' ), '/' );
		if ( '/' === $src || '' === $src ) {
			continue;
		}
		$tgt = seetech_core_map_wp_redirect_target( $r['target_path'] ?? '/' );
		if ( $wpdb->query( $wpdb->prepare( "INSERT IGNORE INTO {$redir_table} (source_path, target_path, http_code) VALUES (%s, %s, %d)", $src, $tgt, 301 ) ) ) {
			$redirects++;
		}
	}

	seetech_core_create_primary_menu();
	flush_rewrite_rules();

	return array(
		'done'      => true,
		'articles'  => $articles,
		'pages'     => $pages,
		'redirects' => $redirects,
		'message'   => sprintf( 'Hoàn tất! Đã nạp thêm %d tin tức, %d trang tĩnh và %d link 301 SEO.', $articles, $pages, $redirects ),
	);
}
