<?php get_header(); ?>
<main class="site-main">
	<div class="container">
		<?php if ( have_posts() ) : ?>
			<div class="grid">
				<?php while ( have_posts() ) : the_post(); ?>
					<article class="card">
						<div class="card-body">
							<h2><a href="<?php the_permalink(); ?>"><?php the_title(); ?></a></h2>
							<p><?php echo esc_html( seetech_excerpt( get_the_excerpt(), 150 ) ); ?></p>
						</div>
					</article>
				<?php endwhile; ?>
			</div>
			<?php the_posts_pagination(); ?>
		<?php else : ?>
			<p><?php esc_html_e( 'No content found.', 'seetech' ); ?></p>
		<?php endif; ?>
	</div>
</main>
<?php get_footer(); ?>
