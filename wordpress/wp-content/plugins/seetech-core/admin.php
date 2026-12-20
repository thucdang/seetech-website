<?php
defined( 'ABSPATH' ) || exit;

function seetech_core_admin_menu() {
	add_menu_page(
		'SEETECH RFQ Requests',
		'Báo giá (RFQ)',
		'manage_options',
		'seetech-rfqs',
		'seetech_core_render_rfq_admin',
		'dashicons-email-alt',
		25
	);

	add_submenu_page(
		'seetech-rfqs',
		'Nạp Dữ liệu & 301 SEO',
		'Nạp Dữ liệu & 301',
		'manage_options',
		'seetech-migration',
		'seetech_core_render_migration_admin'
	);

	add_submenu_page(
		'seetech-rfqs',
		'Cấu hình Email & AI Copilot',
		'Cấu hình & AI',
		'manage_options',
		'seetech-settings',
		'seetech_core_render_settings_admin'
	);
}
add_action( 'admin_menu', 'seetech_core_admin_menu' );

/**
 * Handle CSV (UTF-8 BOM Excel) export directly in wp-admin.
 */
function seetech_core_maybe_export_rfqs_csv() {
	if ( ! is_admin() || ! isset( $_GET['page'], $_GET['seetech_export_csv'] ) || 'seetech-rfqs' !== $_GET['page'] ) {
		return;
	}
	if ( ! current_user_can( 'manage_options' ) ) {
		wp_die( 'Forbidden', 403 );
	}
	check_admin_referer( 'seetech_export_rfqs_csv' );

	global $wpdb;
	$table = $wpdb->prefix . 'seetech_rfqs';
	$rows  = $wpdb->get_results( "SELECT * FROM {$table} ORDER BY created_at DESC LIMIT 1000" );

	header( 'Content-Type: text/csv; charset=UTF-8' );
	header( 'Content-Disposition: attachment; filename="seetech_rfqs_' . gmdate( 'Ymd' ) . '.csv"' );
	echo "\xEF\xBB\xBF";
	$out = fopen( 'php://output', 'w' );
	fputcsv( $out, array( 'Ma RFQ', 'Ngay gui', 'Trang thai', 'Cong ty', 'Nguoi lien he', 'Email', 'Dien thoai', 'Thiet bi yeu cau', 'Ghi chu khach', 'Trang thai Email' ) );
	foreach ( $rows as $row ) {
		$items = json_decode( (string) $row->items_json, true );
		$desc  = array();
		if ( is_array( $items ) ) {
			foreach ( $items as $it ) {
				$desc[] = sprintf( '%s (%s) x%d', $it['product_name'] ?? '', $it['model'] ?? '', (int) ( $it['quantity'] ?? 1 ) );
			}
		}
		fputcsv(
			$out,
			array(
				$row->rfq_number,
				$row->created_at,
				$row->status,
				$row->company,
				$row->name,
				$row->email,
				$row->phone,
				implode( ' | ', $desc ),
				$row->message,
				$row->mail_status,
			)
		);
	}
	fclose( $out );
	exit;
}
add_action( 'admin_init', 'seetech_core_maybe_export_rfqs_csv' );

/**
 * Render RFQ & Outbox Workspace inside wp-admin.
 */
function seetech_core_render_rfq_admin() {
	if ( ! current_user_can( 'manage_options' ) ) {
		return;
	}
	global $wpdb;
	$table  = $wpdb->prefix . 'seetech_rfqs';
	$notice = '';

	// Handle status / notes update or manual email resend
	if ( isset( $_POST['seetech_rfq_action'] ) && check_admin_referer( 'seetech_rfq_admin_action' ) ) {
		$rfq_id = isset( $_POST['rfq_id'] ) ? absint( $_POST['rfq_id'] ) : 0;
		$act    = sanitize_text_field( wp_unslash( $_POST['seetech_rfq_action'] ) );
		$row    = $rfq_id ? $wpdb->get_row( $wpdb->prepare( "SELECT * FROM {$table} WHERE id = %d", $rfq_id ) ) : null;
		if ( $row ) {
			if ( 'update_status' === $act ) {
				$new_status  = sanitize_text_field( wp_unslash( $_POST['status'] ?? 'NEW' ) );
				$admin_notes = sanitize_textarea_field( wp_unslash( $_POST['admin_notes'] ?? '' ) );
				$wpdb->update(
					$table,
					array(
						'status'      => $new_status,
						'admin_notes' => $admin_notes,
					),
					array( 'id' => $rfq_id ),
					array( '%s', '%s' ),
					array( '%d' )
				);
				$notice = sprintf( 'Đã cập nhật %s sang trạng thái %s.', esc_html( $row->rfq_number ), esc_html( $new_status ) );
			} elseif ( 'resend_email' === $act ) {
				$sent = seetech_core_send_rfq_emails( $row );
				$wpdb->update(
					$table,
					array( 'mail_status' => $sent ? 'SENT' : 'FAILED_SMTP' ),
					array( 'id' => $rfq_id ),
					array( '%s' ),
					array( '%d' )
				);
				$notice = $sent
					? sprintf( 'Đã gửi lại email báo giá cho %s thành công.', esc_html( $row->rfq_number ) )
					: 'Chưa cấu hình SMTP trên hosting (đơn vẫn lưu an toàn trong MySQL).';
			}
		}
	}

	$status_filter = isset( $_GET['status_filter'] ) ? sanitize_text_field( wp_unslash( $_GET['status_filter'] ) ) : '';
	$search_q      = isset( $_GET['s'] ) ? sanitize_text_field( wp_unslash( $_GET['s'] ) ) : '';

	$where  = array( '1=1' );
	$params = array();
	if ( $status_filter ) {
		$where[]  = 'status = %s';
		$params[] = $status_filter;
	}
	if ( $search_q ) {
		$like     = '%' . $wpdb->esc_like( $search_q ) . '%';
		$where[]  = '(rfq_number LIKE %s OR company LIKE %s OR name LIKE %s OR email LIKE %s)';
		$params   = array_merge( $params, array( $like, $like, $like, $like ) );
	}
	$sql = "SELECT * FROM {$table} WHERE " . implode( ' AND ', $where ) . ' ORDER BY created_at DESC LIMIT 100';
	if ( ! empty( $params ) ) {
		$rows = $wpdb->get_results( $wpdb->prepare( $sql, $params ) );
	} else {
		$rows = $wpdb->get_results( $sql );
	}

	$export_url = wp_nonce_url( admin_url( 'admin.php?page=seetech-rfqs&seetech_export_csv=1' ), 'seetech_export_rfqs_csv' );
	$statuses   = array( 'NEW', 'PROCESSING', 'WAITING_FOR_INFORMATION', 'QUOTED', 'COMPLETED', 'CANCELLED' );
	?>
	<div class="wrap">
		<h1 class="wp-heading-inline">Quản lý Yêu cầu Báo giá (RFQ)</h1>
		<a href="<?php echo esc_url( $export_url ); ?>" class="page-title-action">Xuất Excel (.csv UTF-8)</a>
		<hr class="wp-header-end">

		<?php if ( $notice ) : ?>
			<div class="notice notice-success is-dismissible"><p><?php echo esc_html( $notice ); ?></p></div>
		<?php endif; ?>

		<form method="get" style="margin: 14px 0; display:flex; gap:8px; align-items:center;">
			<input type="hidden" name="page" value="seetech-rfqs">
			<input type="search" name="s" value="<?php echo esc_attr( $search_q ); ?>" placeholder="Tìm mã RFQ, công ty, email...">
			<select name="status_filter">
				<option value="">Tất cả trạng thái</option>
				<?php foreach ( $statuses as $st ) : ?>
					<option value="<?php echo esc_attr( $st ); ?>" <?php selected( $status_filter, $st ); ?>><?php echo esc_html( $st ); ?></option>
				<?php endforeach; ?>
			</select>
			<button type="submit" class="button">Lọc đơn</button>
		</form>

		<table class="widefat striped">
			<thead>
				<tr>
					<th>Mã RFQ / Ngày</th>
					<th>Khách hàng &amp; Công ty</th>
					<th>Danh sách thiết bị</th>
					<th>Ghi chú &amp; Trạng thái Mail</th>
					<th>Xử lý &amp; Lưu</th>
				</tr>
			</thead>
			<tbody>
			<?php if ( empty( $rows ) ) : ?>
				<tr><td colspan="5">Chưa có yêu cầu báo giá nào.</td></tr>
			<?php else : ?>
				<?php foreach ( $rows as $row ) : ?>
					<?php $items = json_decode( (string) $row->items_json, true ); ?>
					<tr>
						<td>
							<strong><?php echo esc_html( $row->rfq_number ?: ( '#' . $row->id ) ); ?></strong><br>
							<small><?php echo esc_html( $row->created_at ); ?></small><br>
							<span class="dashicons dashicons-tag"></span> <strong><?php echo esc_html( $row->status ); ?></strong>
						</td>
						<td>
							<strong><?php echo esc_html( $row->company ?: 'Khách lẻ' ); ?></strong><br>
							<?php echo esc_html( $row->name ); ?><br>
							<a href="mailto:<?php echo esc_attr( $row->email ); ?>"><?php echo esc_html( $row->email ); ?></a><br>
							SĐT: <?php echo esc_html( $row->phone ); ?>
						</td>
						<td>
							<?php if ( is_array( $items ) && ! empty( $items ) ) : ?>
								<ul style="margin:0; padding-left:16px;">
								<?php foreach ( $items as $it ) : ?>
									<li><strong><?php echo esc_html( $it['product_name'] ?? '' ); ?></strong> (<?php echo esc_html( $it['model'] ?? '' ); ?>) &times; <strong><?php echo (int) ( $it['quantity'] ?? 1 ); ?></strong></li>
								<?php endforeach; ?>
								</ul>
							<?php else : ?>
								<em>Liên hệ tổng quát</em>
							<?php endif; ?>
						</td>
						<td>
							<?php if ( $row->message ) : ?>
								<p style="margin:0 0 6px;"><em>Khách:</em> <?php echo esc_html( $row->message ); ?></p>
							<?php endif; ?>
							<small>Email: <strong><?php echo esc_html( $row->mail_status ); ?></strong></small>
							<form method="post" style="margin-top:6px;">
								<?php wp_nonce_field( 'seetech_rfq_admin_action' ); ?>
								<input type="hidden" name="rfq_id" value="<?php echo (int) $row->id; ?>">
								<input type="hidden" name="seetech_rfq_action" value="resend_email">
								<button type="submit" class="button button-small">Gửi lại Email</button>
							</form>
						</td>
						<td>
							<form method="post">
								<?php wp_nonce_field( 'seetech_rfq_admin_action' ); ?>
								<input type="hidden" name="rfq_id" value="<?php echo (int) $row->id; ?>">
								<input type="hidden" name="seetech_rfq_action" value="update_status">
								<select name="status" style="width:100%; margin-bottom:6px;">
									<?php foreach ( $statuses as $st ) : ?>
										<option value="<?php echo esc_attr( $st ); ?>" <?php selected( strtoupper( $row->status ), $st ); ?>><?php echo esc_html( $st ); ?></option>
									<?php endforeach; ?>
								</select>
								<textarea name="admin_notes" rows="2" style="width:100%; margin-bottom:6px;" placeholder="Ghi chú nội bộ..."><?php echo esc_textarea( (string) $row->admin_notes ); ?></textarea>
								<button type="submit" class="button button-primary button-small">Lưu xử lý</button>
							</form>
						</td>
					</tr>
				<?php endforeach; ?>
			<?php endif; ?>
			</tbody>
		</table>
	</div>
	<?php
}

/**
 * AJAX batched importer handler for Shared Hosting (3 products/request, prevents 60s HTTP timeout).
 */
add_action(
	'wp_ajax_seetech_import_batch',
	function () {
		if ( ! current_user_can( 'manage_options' ) ) {
			wp_send_json_error( array( 'message' => 'Forbidden' ), 403 );
		}
		check_ajax_referer( 'seetech_batch_import_nonce', 'nonce' );
		$step      = sanitize_text_field( wp_unslash( $_POST['step'] ?? 'taxonomies' ) );
		$offset    = absint( $_POST['offset'] ?? 0 );
		$overwrite = ! empty( $_POST['overwrite'] );
		$res       = seetech_core_import_legacy_batch( $step, $offset, 3, $overwrite );
		if ( ! empty( $res['error'] ) ) {
			wp_send_json_error( $res );
		}
		wp_send_json_success( $res );
	}
);

/**
 * Render 1-Click Legacy Data Migration & 110 Redirects page in wp-admin.
 */
function seetech_core_render_migration_admin() {
	if ( ! current_user_can( 'manage_options' ) ) {
		return;
	}
	$result_notice = '';
	if ( isset( $_POST['seetech_run_import'] ) && check_admin_referer( 'seetech_run_import_nonce' ) ) {
		$overwrite = ! empty( $_POST['overwrite_existing'] );
		$res       = seetech_core_import_legacy( $overwrite );
		if ( ! empty( $res['error'] ) ) {
			$result_notice = 'Lỗi: ' . $res['error'];
		} else {
			$result_notice = sprintf(
				'Đã nạp thành công: %d sản phẩm, %d ảnh, %d bài viết, %d trang tĩnh, %d link chuyển hướng 301.',
				(int) ( $res['products'] ?? 0 ),
				(int) ( $res['images'] ?? 0 ),
				(int) ( $res['articles'] ?? 0 ),
				(int) ( $res['pages'] ?? 0 ),
				(int) ( $res['redirects'] ?? 0 )
			);
		}
	}

	if ( isset( $_POST['seetech_add_redirect'] ) && check_admin_referer( 'seetech_add_redirect_nonce' ) ) {
		global $wpdb;
		$src = '/' . ltrim( sanitize_text_field( wp_unslash( $_POST['source_path'] ?? '' ) ), '/' );
		$tgt = sanitize_text_field( wp_unslash( $_POST['target_path'] ?? '/' ) );
		if ( strlen( $src ) > 1 ) {
			$wpdb->replace(
				$wpdb->prefix . 'seetech_redirects',
				array(
					'source_path' => $src,
					'target_path' => $tgt,
					'http_code'   => 301,
				),
				array( '%s', '%s', '%d' )
			);
			$result_notice = 'Đã lưu quy tắc 301 Redirect: ' . $src . ' → ' . $tgt;
		}
	}

	global $wpdb;
	$prod_count  = wp_count_posts( 'seetech_product' )->publish ?? 0;
	$art_count   = wp_count_posts( 'seetech_article' )->publish ?? 0;
	$redir_table = $wpdb->prefix . 'seetech_redirects';
	$redir_rows  = $wpdb->get_results( "SELECT * FROM {$redir_table} ORDER BY id DESC LIMIT 120" );
	$ajax_nonce  = wp_create_nonce( 'seetech_batch_import_nonce' );
	?>
	<div class="wrap">
		<h1>Nạp Dữ liệu Web Cũ &amp; Quản lý 301 Redirect SEO</h1>
		<?php if ( $result_notice ) : ?>
			<div class="notice notice-success is-dismissible"><p><strong><?php echo esc_html( $result_notice ); ?></strong></p></div>
		<?php endif; ?>

		<div class="card" style="max-width:820px; padding:20px; margin-top:16px;">
			<h2>1-Click Import từ Backup Web30s (64 Sản phẩm + 313 Ảnh + 110 URL 301)</h2>
			<p>Hiện trạng trong WordPress MySQL: <strong><?php echo (int) $prod_count; ?> sản phẩm</strong>, <strong><?php echo (int) $art_count; ?> bài viết</strong>, <strong><?php echo count( $redir_rows ); ?> quy tắc 301 Redirect</strong>.</p>
			<p><label><input type="checkbox" id="seetechOverwriteCb" value="1"> Cập nhật ghi đè sản phẩm đã có (nếu cần làm mới thông số/ảnh)</label></p>
			<button type="button" id="seetechBatchBtn" class="button button-primary button-hero">
				Nạp Toàn bộ Dữ liệu (Chạy chia đợt an toàn cho Shared Hosting)
			</button>
			<div id="seetechBatchProgress" style="display:none;margin-top:14px;padding:12px;background:#f8fafc;border:1px solid #cbd5e1;font-weight:700;"></div>
			<script>
			(function(){
				var btn = document.getElementById('seetechBatchBtn');
				var box = document.getElementById('seetechBatchProgress');
				if (!btn) return;
				btn.addEventListener('click', function(){
					btn.disabled = true;
					box.style.display = 'block';
					box.textContent = 'Đang khởi tạo danh mục & hãng...';
					var overwrite = document.getElementById('seetechOverwriteCb').checked ? '1' : '0';
					function runStep(step, offset) {
						var fd = new FormData();
						fd.append('action', 'seetech_import_batch');
						fd.append('nonce', '<?php echo esc_js( $ajax_nonce ); ?>');
						fd.append('step', step);
						fd.append('offset', String(offset));
						fd.append('overwrite', overwrite);
						fetch(ajaxurl, { method: 'POST', body: fd })
							.then(function(r){ return r.json(); })
							.then(function(res){
								if (!res || !res.success) {
									box.textContent = 'Lỗi: ' + ((res && res.data && res.data.message) || 'Import thất bại');
									btn.disabled = false;
									return;
								}
								var d = res.data;
								box.textContent = d.message;
								if (d.done) {
									btn.disabled = false;
									setTimeout(function(){ location.reload(); }, 1200);
								} else {
									runStep(d.next_step, d.next_offset || 0);
								}
							})
							.catch(function(){
								box.textContent = 'Mất kết nối tạm thời — bấm lại nút để chạy tiếp từ sản phẩm chưa nạp.';
								btn.disabled = false;
							});
					}
					runStep('taxonomies', 0);
				});
			})();
			</script>
		</div>

		<div class="card" style="max-width:820px; padding:20px; margin-top:20px;">
			<h2>Thêm / Kiểm tra Quy tắc 301 Redirect</h2>
			<form method="post" style="display:flex; gap:8px; flex-wrap:wrap; margin-bottom:14px;">
				<?php wp_nonce_field( 'seetech_add_redirect_nonce' ); ?>
				<input type="text" name="source_path" placeholder="/duong-dan-cu" style="width:280px;" required>
				<input type="text" name="target_path" placeholder="/products/duong-dan-moi/" style="width:320px;" required>
				<button type="submit" name="seetech_add_redirect" value="1" class="button">Lưu 301</button>
			</form>
			<div style="max-height:360px; overflow:auto;">
				<table class="widefat striped">
					<thead><tr><th>URL cũ (Web30s)</th><th>Chuyển 301 tới</th><th>Lượt</th></tr></thead>
					<tbody>
					<?php foreach ( $redir_rows as $r ) : ?>
						<tr>
							<td><code><?php echo esc_html( $r->source_path ); ?></code></td>
							<td><code><?php echo esc_html( $r->target_path ); ?></code></td>
							<td><?php echo (int) $r->hits; ?></td>
						</tr>
					<?php endforeach; ?>
					</tbody>
				</table>
			</div>
		</div>
	</div>
	<?php
}

/**
 * Render Sales Email, Security Hardening, and optional Gemini AI Copilot page in wp-admin.
 */
function seetech_core_render_settings_admin() {
	if ( ! current_user_can( 'manage_options' ) ) {
		return;
	}
	$notice     = '';
	$ai_preview = null;

	if ( isset( $_POST['seetech_save_settings'] ) && check_admin_referer( 'seetech_save_settings_nonce' ) ) {
		update_option( 'seetech_sales_email', sanitize_text_field( wp_unslash( $_POST['seetech_sales_email'] ?? '' ) ) );
		update_option( 'seetech_hotline', sanitize_text_field( wp_unslash( $_POST['seetech_hotline'] ?? '0937 668 993 - 0938 637 063' ) ) );
		update_option( 'seetech_gemini_api_key', trim( sanitize_text_field( wp_unslash( $_POST['seetech_gemini_api_key'] ?? '' ) ) ) );
		$notice = 'Đã lưu cấu hình.';
	}

	if ( isset( $_POST['seetech_ai_generate'] ) && check_admin_referer( 'seetech_ai_generate_nonce' ) ) {
		$notes      = sanitize_textarea_field( wp_unslash( $_POST['ai_raw_notes'] ?? '' ) );
		$brand_hint = sanitize_text_field( wp_unslash( $_POST['ai_brand_hint'] ?? '' ) );
		$ai_preview = seetech_core_ai_create_draft_product( $notes, $brand_hint );
		if ( ! empty( $ai_preview['error'] ) ) {
			$notice = 'AI Copilot: ' . $ai_preview['error'];
		} else {
			$notice = sprintf( 'Đã tạo bản nháp Sản phẩm #%d (%s) ở trạng thái Chờ duyệt (Draft)!', (int) $ai_preview['post_id'], esc_html( $ai_preview['title'] ) );
		}
	}

	$sales_email = get_option( 'seetech_sales_email', get_option( 'admin_email' ) );
	$hotline     = get_option( 'seetech_hotline', '0937 668 993 - 0938 637 063' );
	$gemini_key  = get_option( 'seetech_gemini_api_key', '' );
	?>
	<div class="wrap">
		<h1>Cấu hình Báo giá, Bảo mật &amp; AI Tạo Nháp Sản phẩm</h1>
		<?php if ( $notice ) : ?>
			<div class="notice notice-success is-dismissible"><p><?php echo esc_html( $notice ); ?></p></div>
		<?php endif; ?>

		<div class="card" style="max-width:780px; padding:20px; margin-top:16px;">
			<h2>Email nhận Báo giá &amp; Bảo mật tích hợp</h2>
			<form method="post">
				<?php wp_nonce_field( 'seetech_save_settings_nonce' ); ?>
				<table class="form-table">
					<tr>
						<th>Email nhận thông báo RFQ</th>
						<td><input type="text" name="seetech_sales_email" value="<?php echo esc_attr( $sales_email ); ?>" class="regular-text" placeholder="support@seetech.com.vn, sales@seetech.com.vn"></td>
					</tr>
					<tr>
						<th>Hotline hiển thị</th>
						<td><input type="text" name="seetech_hotline" value="<?php echo esc_attr( $hotline ); ?>" class="regular-text"></td>
					</tr>
					<tr>
						<th>Google Gemini API Key (tùy chọn)</th>
						<td>
							<input type="password" name="seetech_gemini_api_key" value="<?php echo esc_attr( $gemini_key ); ?>" class="regular-text" placeholder="AIza...">
							<p class="description">Miễn phí trong WordPress: chỉ dùng khi bạn muốn bấm AI tạo nháp sản phẩm từ thông số hãng.</p>
						</td>
					</tr>
				</table>
				<p><button type="submit" name="seetech_save_settings" value="1" class="button button-primary">Lưu cấu hình</button></p>
			</form>
			<p><strong>Bảo mật đang bật sẵn (0đ plugin):</strong> Khóa XML-RPC, chặn lộ username (`/wp-json/wp/v2/users` &amp; `?author=`), giới hạn đăng nhập sai 5 lần / 15 phút.</p>
		</div>

		<div class="card" style="max-width:780px; padding:20px; margin-top:20px;">
			<h2>AI Tạo Nháp Sản phẩm nhanh (Lưu ở trạng thái Draft để bạn kiểm duyệt)</h2>
			<form method="post">
				<?php wp_nonce_field( 'seetech_ai_generate_nonce' ); ?>
				<p><input type="text" name="ai_brand_hint" placeholder="Hãng sản xuất (VD: Lumantek, Canon, Sony)" class="regular-text"></p>
				<p><textarea name="ai_raw_notes" rows="6" style="width:100%;" placeholder="Dán bảng thông số kỹ thuật từ website hãng hoặc PDF vào đây..." required></textarea></p>
				<button type="submit" name="seetech_ai_generate" value="1" class="button button-secondary">Tạo Bản nháp Sản phẩm (Draft)</button>
			</form>
			<?php if ( ! empty( $ai_preview['edit_url'] ) ) : ?>
				<p style="margin-top:12px;"><a class="button button-primary" href="<?php echo esc_url( $ai_preview['edit_url'] ); ?>">Mở Chỉnh sửa &amp; Đăng ngay &raquo;</a></p>
			<?php endif; ?>
		</div>
	</div>
	<?php
}
