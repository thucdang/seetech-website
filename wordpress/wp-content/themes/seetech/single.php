<?php
get_header();
?>
<main class="site-main">
	<div class="container">
		<?php while ( have_posts() ) : the_post(); ?>
			<article style="background:#fff;border:1px solid var(--border);border-radius:4px;padding:28px;max-width:920px;">
				<small style="color:var(--orange);font-weight:700;"><?php echo esc_html( get_the_date( 'd/m/Y' ) ); ?></small>
				<h1 style="margin:8px 0 16px;padding-bottom:12px;border-bottom:2px solid var(--amber);font-size:26px;font-weight:800;color:var(--ink);"><?php the_title(); ?></h1>
				<div class="entry-content"><?php the_content(); ?></div>
			</article>
		<?php endwhile; ?>
	</div>
</main>
<?php get_footer(); ?>
