<?php
get_header();
?>
<main class="site-main">
	<div class="container">
		<header class="archive-header" style="padding-bottom:10px;margin-bottom:20px;">
			<h1 style="margin:0;font-size:22px;font-weight:800;">Kết quả tìm kiếm: &ldquo;<?php echo esc_html( get_search_query() ); ?>&rdquo;</h1>
		</header>
		<?php if ( have_posts() ) : ?>
			<div class="grid">
				<?php while ( have_posts() ) : the_post(); ?>
					<?php if ( 'seetech_product' === get_post_type() ) : ?>
						<?php seetech_render_product_card( get_the_ID() ); ?>
					<?php else : ?>
						<article class="card">
							<div class="card-body">
								<h3><a href="<?php the_permalink(); ?>"><?php the_title(); ?></a></h3>
								<p><?php echo esc_html( seetech_excerpt( get_the_excerpt(), 140 ) ); ?></p>
							</div>
						</article>
					<?php endif; ?>
				<?php endwhile; ?>
			</div>
			<?php the_posts_pagination(); ?>
		<?php else : ?>
			<div style="background:#fff;border:1px solid var(--border);padding:32px;text-align:center;">
				Không tìm thấy sản phẩm hoặc bài viết phù hợp.
				<div style="margin-top:14px;"><a class="btn btn-primary" href="<?php echo esc_url( get_post_type_archive_link( 'seetech_product' ) ); ?>">Xem toàn bộ Sản phẩm</a></div>
			</div>
		<?php endif; ?>
	</div>
</main>
<?php get_footer(); ?>
