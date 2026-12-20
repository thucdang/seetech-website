<?php
get_header();
?>
<main class="site-main">
	<div class="container">
		<header class="archive-header" style="padding-bottom:10px;margin-bottom:20px;">
			<h1 style="margin:0;font-size:24px;font-weight:800;">Tin tức &amp; Giải pháp Kỹ thuật Broadcast</h1>
		</header>
		<div class="grid-3">
			<?php if ( have_posts() ) : while ( have_posts() ) : the_post(); ?>
				<article class="card">
					<div class="card-body">
						<small style="color:var(--orange);font-weight:700;"><?php echo esc_html( get_the_date( 'd/m/Y' ) ); ?></small>
						<h3 style="margin-top:6px;"><a href="<?php the_permalink(); ?>"><?php the_title(); ?></a></h3>
						<p style="font-size:13px;color:#555;margin-top:8px;"><?php echo esc_html( seetech_excerpt( get_the_excerpt(), 180 ) ); ?></p>
					</div>
				</article>
			<?php endwhile; else : ?>
				<p>Chưa có bài viết nào.</p>
			<?php endif; ?>
		</div>
		<?php the_posts_pagination(); ?>
	</div>
</main>
<?php get_footer(); ?>
