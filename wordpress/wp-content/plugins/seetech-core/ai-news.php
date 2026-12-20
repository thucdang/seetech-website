<?php
defined( 'ABSPATH' ) || exit;

const SEETECH_AI_NEWS_OPTION = 'seetech_ai_news_settings';
const SEETECH_AI_NEWS_HOOK = 'seetech_ai_news_weekly';

function seetech_ai_news_defaults() {
	return array(
		'enabled' => '0',
		'api_key' => '',
		'model' => 'gemini-3.8-flash',
		'topics' => 'Broadcast, 12G-SDI, NDI, Lumantek, Libec, giải pháp dự án, remote production, AI in broadcast, IBC, NAB, BCA',
		'count' => 6,
	);
}

function seetech_ai_news_settings() {
	$settings = wp_parse_args( get_option( SEETECH_AI_NEWS_OPTION, array() ), seetech_ai_news_defaults() );
	$settings['api_key'] = (string) ( $settings['api_key'] ?? '' );
	return $settings;
}

function seetech_ai_news_schedule() {
	$settings = seetech_ai_news_settings();
	if ( '1' !== $settings['enabled'] || empty( $settings['api_key'] ) ) {
		return;
	}
	if ( ! wp_next_scheduled( SEETECH_AI_NEWS_HOOK ) ) {
		wp_schedule_event( strtotime( 'next monday 08:00' ), 'weekly', SEETECH_AI_NEWS_HOOK );
	}
}
add_action( 'init', 'seetech_ai_news_schedule' );

function seetech_ai_news_add_menu() {
	add_menu_page(
		'Tin AI tự động',
		'Tin AI tự động',
		'manage_options',
		'seetech-ai-news',
		'seetech_ai_news_render_page',
		'dashicons-calendar-alt',
		26
	);
}
add_action( 'admin_menu', 'seetech_ai_news_add_menu', 20 );

function seetech_ai_news_prune() {
	$posts = get_posts(
		array(
			'post_type' => 'seetech_article',
			'post_status' => 'any',
			'posts_per_page' => -1,
			'orderby' => 'date',
			'order' => 'DESC',
			'fields' => 'ids',
		)
	);
	foreach ( array_slice( $posts, 20 ) as $post_id ) {
		wp_delete_post( $post_id, true );
	}
}

function seetech_ai_news_parse_json( $text ) {
	$text = trim( (string) $text );
	$text = preg_replace('/^```(?:json)?\s*/i', '', $text);
	$text = preg_replace('/\s*```$/', '', $text);
	$data = json_decode( $text, true );
	return is_array( $data ) ? $data : array();
}

function seetech_ai_news_call_gemini( $settings ) {
	$count = max( 1, min( 10, absint( $settings['count'] ) ) );
	$prompt = sprintf(
		"Bạn là biên tập viên công nghệ broadcast. Hãy tạo %d bài nháp bằng tiếng Việt cho website SEETECH.\nChủ đề ưu tiên: %s.\nYêu cầu:\n- Không bịa tin thời sự, số liệu, tên công ty hoặc tuyên bố chưa kiểm chứng.\n- Ưu tiên bài evergreen, hướng dẫn, giải pháp kỹ thuật và xu hướng dài hạn.\n- Không viết như tin nóng trừ khi chủ đề có xác nhận rõ ràng; nếu thiếu dữ liệu mới, ghi 'Cần xác minh' trong bài.\n- Mỗi bài 700-1200 chữ, có tiêu đề, excerpt 300 ký tự, nội dung HTML đơn giản (<h2>, <p>, <ul>, <li>).\n- Trả đúng JSON array, không markdown, mỗi phần tử có keys title, excerpt, content.\n",
		$count,
		(string) $settings['topics']
	);
	$model = sanitize_text_field( $settings['model'] ?: 'gemini-3.8-flash' );
	$url = 'https://generativelanguage.googleapis.com/v1beta/models/' . rawurlencode( $model ) . ':generateContent?key=' . rawurlencode( $settings['api_key'] );
	$response = wp_remote_post(
		$url,
		array(
			'timeout' => 45,
			'connect_timeout' => 15,
			'headers' => array( 'Content-Type' => 'application/json' ),
			'body' => wp_json_encode(
				array(
					'contents' => array( array( 'parts' => array( array( 'text' => $prompt ) ) ) ),
					'generationConfig' => array( 'temperature' => 0.5, 'responseMimeType' => 'application/json' ),
				)
			),
		)
	);
	if ( is_wp_error( $response ) ) {
		return new WP_Error(
			$response->get_error_code(),
			$response->get_error_message() . ' Kiểm tra DNS/outbound HTTPS hoặc firewall của hosting tới generativelanguage.googleapis.com.'
		);
	}
	$code = wp_remote_retrieve_response_code( $response );
	$body = json_decode( wp_remote_retrieve_body( $response ), true );
	if ( $code < 200 || $code >= 300 ) {
		$message = $body['error']['message'] ?? 'Gemini API request failed';
		return new WP_Error( 'gemini_error', $message );
	}
	$text = $body['candidates'][0]['content']['parts'][0]['text'] ?? '';
	return seetech_ai_news_parse_json( $text );
}

function seetech_ai_news_run() {
	$settings = seetech_ai_news_settings();
	if ( empty( $settings['api_key'] ) ) {
		return new WP_Error( 'missing_key', 'Chưa cấu hình Gemini API key.' );
	}
	$articles = seetech_ai_news_call_gemini( $settings );
	if ( is_wp_error( $articles ) ) {
		return $articles;
	}
	if ( empty( $articles ) ) {
		return new WP_Error( 'invalid_response', 'Gemini không trả JSON bài viết hợp lệ.' );
	}
	$created = 0;
	foreach ( array_slice( $articles, 0, max( 1, min( 10, absint( $settings['count'] ) ) ) ) as $article ) {
		$title = sanitize_text_field( $article['title'] ?? '' );
		if ( '' === $title ) {
			continue;
		}
		$post_id = wp_insert_post(
			array(
				'post_type' => 'seetech_article',
				'post_status' => 'draft',
				'post_title' => $title,
				'post_excerpt' => wp_strip_all_tags( $article['excerpt'] ?? '' ),
				'post_content' => wp_kses_post( $article['content'] ?? '' ),
			),
			true
		);
		if ( ! is_wp_error( $post_id ) ) {
			update_post_meta( $post_id, '_seetech_ai_generated', '1' );
			$created++;
		}
	}
	seetech_ai_news_prune();
	return $created;
}
add_action( SEETECH_AI_NEWS_HOOK, 'seetech_ai_news_run' );

function seetech_ai_news_render_page() {
	if ( ! current_user_can( 'manage_options' ) ) {
		return;
	}
	$notice = '';
	if ( isset( $_POST['seetech_ai_news_save'] ) ) {
		check_admin_referer( 'seetech_ai_news_save' );
		$current = seetech_ai_news_settings();
		$api_key = trim( (string) ( $_POST['api_key'] ?? '' ) );
		$current['enabled'] = ! empty( $_POST['enabled'] ) ? '1' : '0';
		$current['model'] = sanitize_text_field( wp_unslash( $_POST['model'] ?? 'gemini-3.8-flash' ) );
		$current['topics'] = sanitize_textarea_field( wp_unslash( $_POST['topics'] ?? '' ) );
		$current['count'] = absint( $_POST['count'] ?? 6 );
		if ( '' !== $api_key ) {
			$current['api_key'] = $api_key;
		}
		update_option( SEETECH_AI_NEWS_OPTION, $current );
		seetech_ai_news_schedule();
		$notice = 'Đã lưu cấu hình Tin AI.';
	}
	if ( isset( $_POST['seetech_ai_news_run'] ) ) {
		check_admin_referer( 'seetech_ai_news_run' );
		$result = seetech_ai_news_run();
		$notice = is_wp_error( $result ) ? 'Lỗi: ' . $result->get_error_message() : 'Đã tạo ' . (int) $result . ' bài nháp và dọn theo quy tắc giữ 20 bài mới nhất.';
	}
	$settings = seetech_ai_news_settings();
	?>
	<div class="wrap">
		<h1>Tin AI tự động</h1>
		<?php if ( $notice ) : ?>
			<div class="notice notice-success"><p><?php echo esc_html( $notice ); ?></p></div>
		<?php endif; ?>
		<div class="card" style="max-width:820px;padding:20px;">
			<form method="post">
				<?php wp_nonce_field( 'seetech_ai_news_save' ); ?>
				<p><label><input type="checkbox" name="enabled" value="1" <?php checked( '1', $settings['enabled'] ); ?>> Bật lịch tạo tin hàng tuần</label></p>
				<p><label>Google Gemini API key<br><input type="password" name="api_key" value="" class="regular-text" autocomplete="off" placeholder="<?php echo $settings['api_key'] ? 'Đã cấu hình - nhập lại nếu muốn thay đổi' : 'Nhập API key'; ?>"></label></p>
				<p><label>Model Gemini<br><input type="text" name="model" value="<?php echo esc_attr( $settings['model'] ); ?>" class="regular-text"></label></p>
				<p><label>Số bài mỗi lần<br><input type="number" name="count" min="1" max="10" value="<?php echo esc_attr( $settings['count'] ); ?>"></label></p>
				<p><label>Chủ đề<br><textarea name="topics" rows="5" class="large-text"><?php echo esc_textarea( $settings['topics'] ); ?></textarea></label></p>
				<p><strong>Quy tắc dọn tin:</strong> giữ 20 bài `seetech_article` mới nhất và xóa vĩnh viễn các bài còn lại. Chỉ tạo bài ở trạng thái nháp.</p>
				<p><button type="submit" name="seetech_ai_news_save" value="1" class="button button-primary">Lưu cấu hình</button></p>
			</form>
			<hr>
			<form method="post">
				<?php wp_nonce_field( 'seetech_ai_news_run' ); ?>
				<button type="submit" name="seetech_ai_news_run" value="1" class="button">Tạo thử ngay</button>
			</form>
		</div>
	</div>
	<?php
}
