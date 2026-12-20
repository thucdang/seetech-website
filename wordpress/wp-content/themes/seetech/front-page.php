<?php
get_header();

$featured_products = new WP_Query(
	array(
		'post_type'      => 'seetech_product',
		'posts_per_page' => 8,
		'meta_key'       => '_seetech_is_featured',
		'meta_value'     => '1',
	)
);
if ( ! $featured_products->have_posts() ) {
	$featured_products = new WP_Query(
		array(
			'post_type'      => 'seetech_product',
			'posts_per_page' => 8,
		)
	);
}

$articles = new WP_Query(
	array(
		'post_type'      => 'seetech_article',
		'posts_per_page' => 4,
	)
);

$parent_categories = get_terms(
	array(
		'taxonomy'   => 'seetech_category',
		'parent'     => 0,
		'hide_empty' => false,
	)
);
$total_products = (int) ( wp_count_posts( 'seetech_product' )->publish ?? 0 );
?>
<main class="site-main">
	<div class="container">
		<div class="home-layout">
			<aside>
				<div class="category-menu">
					<h2>Menu Sản phẩm</h2>
					<ul>
						<?php if ( ! is_wp_error( $parent_categories ) && ! empty( $parent_categories ) ) : ?>
							<?php foreach ( $parent_categories as $category ) : ?>
								<li>
									<a href="<?php echo esc_url( add_query_arg( 'category', $category->slug, get_post_type_archive_link( 'seetech_product' ) ) ); ?>">
										<span><?php echo esc_html( $category->name ); ?></span>
										<span>&rsaquo;</span>
									</a>
									<?php
									$children = get_terms(
										array(
											'taxonomy'   => 'seetech_category',
											'parent'     => $category->term_id,
											'hide_empty' => false,
										)
									);
									if ( ! is_wp_error( $children ) && ! empty( $children ) ) :
										foreach ( $children as $sub ) :
											?>
											<a class="subcat-link" href="<?php echo esc_url( add_query_arg( 'category', $sub->slug, get_post_type_archive_link( 'seetech_product' ) ) ); ?>">
												&bull; <?php echo esc_html( $sub->name ); ?>
											</a>
											<?php
										endforeach;
									endif;
									?>
								</li>
							<?php endforeach; ?>
						<?php endif; ?>
					</ul>
				</div>

				<div class="sidebar-box">
					<h3>Cổng Dữ liệu Thiết bị</h3>
					<p style="margin:0;">Đang lưu trữ <strong><?php echo (int) $total_products; ?> thiết bị</strong> chuyên dụng từ 13 hãng Broadcast &amp; Pro-AV.</p>
				</div>
			</aside>

			<div>
				<section class="hero">
					<span class="eyebrow">NHÀ PHÂN PHỐI CHÍNH THỨC LUMANTEK, LIBEC, INSTA360</span>
					<h1>Giải pháp Thiết bị Truyền hình Broadcast &amp; Livestream Chuyên nghiệp</h1>
					<p>Tư vấn cấu hình trường quay 12G-SDI / NDI / SMPTE ST 2110, cung cấp thiết bị chính hãng và lập báo giá dự án B2B nhanh chóng trong 24h.</p>
					<div class="hero-actions">
						<a class="btn btn-primary" href="<?php echo esc_url( get_post_type_archive_link( 'seetech_product' ) ); ?>">Khám phá Danh mục Thiết bị</a>
						<a class="btn btn-outline" href="<?php echo esc_url( home_url( '/contact/' ) ); ?>">Tư vấn &amp; Lập báo giá Dự án</a>
					</div>
				</section>

				<div class="distributors-grid">
					<div class="dist-card"><div class="dist-badge">Authorized Distributor</div><div class="dist-name">LUMANTEK</div><div class="dist-desc">Converters, Switchers &amp; 12G-SDI Broadcast</div></div>
					<div class="dist-card"><div class="dist-badge">Official Partner</div><div class="dist-name">CANON &amp; SONY</div><div class="dist-desc">Ống kính Broadcast &amp; Máy quay Chuyên dụng</div></div>
					<div class="dist-card"><div class="dist-badge">Authorized Dealer</div><div class="dist-name">LIBEC &amp; GIZOMOS</div><div class="dist-desc">Chân máy, Dolly &amp; Gimbal Studio</div></div>
					<div class="dist-card"><div class="dist-badge">Pro Audio &amp; Stream</div><div class="dist-name">INSTA360 &amp; WMS</div><div class="dist-desc">Camera 360 Pro &amp; Streaming Server</div></div>
				</div>
			</div>
		</div>

		<div class="section-title">
			<h2>Sản phẩm SEETECH Tiêu biểu</h2>
			<a href="<?php echo esc_url( get_post_type_archive_link( 'seetech_product' ) ); ?>">Xem toàn bộ <?php echo (int) $total_products; ?> thiết bị &rsaquo;</a>
		</div>
		<div class="grid">
			<?php
			while ( $featured_products->have_posts() ) :
				$featured_products->the_post();
				seetech_render_product_card( get_the_ID() );
			endwhile;
			wp_reset_postdata();
			?>
		</div>

		<div class="section-title">
			<h2>Tin tức &amp; Giải pháp Kỹ thuật</h2>
			<a href="<?php echo esc_url( get_post_type_archive_link( 'seetech_article' ) ); ?>">Xem tất cả &rsaquo;</a>
		</div>
		<div class="grid">
			<?php while ( $articles->have_posts() ) : $articles->the_post(); ?>
				<article class="card">
					<div class="card-body">
						<small style="color:var(--orange);font-weight:700;"><?php echo esc_html( get_the_date( 'd/m/Y' ) ); ?></small>
						<h3 style="margin-top:6px;"><a href="<?php the_permalink(); ?>"><?php the_title(); ?></a></h3>
						<p style="font-size:12px;color:#666;margin-top:6px;"><?php echo esc_html( seetech_excerpt( get_the_excerpt(), 130 ) ); ?></p>
					</div>
				</article>
			<?php endwhile; ?>
			<?php wp_reset_postdata(); ?>
		</div>
	</div>
</main>
<?php get_footer(); ?>
