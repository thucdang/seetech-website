<?php
get_header();
$categories = get_terms( array( 'taxonomy' => 'seetech_category', 'hide_empty' => false ) );
$brands     = get_terms( array( 'taxonomy' => 'seetech_brand', 'hide_empty' => false ) );
$cur_cat    = isset( $_GET['category'] ) ? sanitize_title( wp_unslash( $_GET['category'] ) ) : ( is_tax( 'seetech_category' ) ? get_queried_object()->slug : '' );
$cur_brand  = isset( $_GET['brand'] ) ? sanitize_title( wp_unslash( $_GET['brand'] ) ) : ( is_tax( 'seetech_brand' ) ? get_queried_object()->slug : '' );
$cur_q      = isset( $_GET['q'] ) ? sanitize_text_field( wp_unslash( $_GET['q'] ) ) : '';
$cur_sort   = isset( $_GET['sort'] ) ? sanitize_text_field( wp_unslash( $_GET['sort'] ) ) : '';
global $wp_query;
?>
<main class="site-main">
	<div class="container">
		<header class="archive-header" style="display:flex;justify-content:space-between;align-items:center;padding-bottom:10px;margin-bottom:16px;">
			<h1 style="margin:0;font-size:22px;font-weight:800;"><?php echo is_tax() ? esc_html( single_term_title( '', false ) ) : 'Danh mục Thiết bị Broadcast & Pro-AV'; ?></h1>
			<span style="font-size:13px;font-weight:700;color:var(--orange);">Hiển thị <?php echo (int) $wp_query->found_posts; ?> sản phẩm</span>
		</header>

		<form class="filter-bar" method="get" action="<?php echo esc_url( get_post_type_archive_link( 'seetech_product' ) ); ?>">
			<input type="search" name="q" value="<?php echo esc_attr( $cur_q ); ?>" placeholder="Tìm tên hoặc model...">
			<select name="category">
				<option value="">Tất cả Danh mục</option>
				<?php if ( ! is_wp_error( $categories ) ) : foreach ( $categories as $c ) : ?>
					<option value="<?php echo esc_attr( $c->slug ); ?>" <?php selected( $cur_cat, $c->slug ); ?>><?php echo esc_html( $c->name ); ?></option>
				<?php endforeach; endif; ?>
			</select>
			<select name="brand">
				<option value="">Tất cả Hãng</option>
				<?php if ( ! is_wp_error( $brands ) ) : foreach ( $brands as $b ) : ?>
					<option value="<?php echo esc_attr( $b->slug ); ?>" <?php selected( $cur_brand, $b->slug ); ?>><?php echo esc_html( $b->name ); ?></option>
				<?php endforeach; endif; ?>
			</select>
			<select name="sort">
				<option value="">Mặc định</option>
				<option value="name_asc" <?php selected( $cur_sort, 'name_asc' ); ?>>Tên A-Z</option>
				<option value="price_asc" <?php selected( $cur_sort, 'price_asc' ); ?>>Giá tăng dần</option>
				<option value="price_desc" <?php selected( $cur_sort, 'price_desc' ); ?>>Giá giảm dần</option>
			</select>
			<button type="submit" class="btn btn-primary" style="padding:8px 16px;">Lọc thiết bị</button>
			<?php if ( $cur_cat || $cur_brand || $cur_q || $cur_sort ) : ?>
				<a href="<?php echo esc_url( get_post_type_archive_link( 'seetech_product' ) ); ?>" style="font-size:12px;color:#dc2626;font-weight:700;">Xóa bộ lọc</a>
			<?php endif; ?>
		</form>

		<?php if ( have_posts() ) : ?>
			<div class="grid">
				<?php while ( have_posts() ) : the_post(); seetech_render_product_card( get_the_ID() ); endwhile; ?>
			</div>
			<?php the_posts_pagination( array( 'mid_size' => 2, 'prev_text' => '&lsaquo; Trước', 'next_text' => 'Sau &rsaquo;' ) ); ?>
		<?php else : ?>
			<div style="background:#fff;border:1px solid var(--border);padding:32px;text-align:center;">Không tìm thấy thiết bị phù hợp bộ lọc.</div>
		<?php endif; ?>
	</div>
</main>
<?php get_footer(); ?>
