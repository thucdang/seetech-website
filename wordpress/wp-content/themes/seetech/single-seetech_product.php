<?php
get_header();
while ( have_posts() ) :
	the_post();
	$pid        = get_the_ID();
	$sku        = get_post_meta( $pid, '_seetech_sku', true ) ?: get_post_field( 'post_name', $pid );
	$highlights = get_post_meta( $pid, '_seetech_short_highlights', true );
	$stock      = get_post_meta( $pid, '_seetech_stock_status', true ) ?: 'IN_STOCK';
	$brands     = wp_get_post_terms( $pid, 'seetech_brand', array( 'fields' => 'names' ) );
	$brand_name = ! empty( $brands ) ? $brands[0] : 'SEETECH';
	$cats       = wp_get_post_terms( $pid, 'seetech_category' );
	$cat_main   = ! empty( $cats ) ? $cats[0] : null;

	$gallery_raw = array_filter( array_map( 'absint', explode( ',', (string) get_post_meta( $pid, '_seetech_gallery_ids', true ) ) ) );
	if ( empty( $gallery_raw ) && has_post_thumbnail( $pid ) ) {
		$gallery_raw = array( get_post_thumbnail_id( $pid ) );
	}
	$specs = json_decode( (string) get_post_meta( $pid, '_seetech_specs_json', true ), true );
	$specs = is_array( $specs ) ? $specs : array();
	$pdfs  = json_decode( (string) get_post_meta( $pid, '_seetech_pdfs_json', true ), true );
	$pdfs  = is_array( $pdfs ) ? $pdfs : array();
	?>
	<main class="site-main">
		<div class="container">
			<nav class="breadcrumb" aria-label="Breadcrumb">
				<a href="<?php echo esc_url( home_url( '/' ) ); ?>">Trang chủ</a><span>/</span>
				<a href="<?php echo esc_url( get_post_type_archive_link( 'seetech_product' ) ); ?>">Sản phẩm</a>
				<?php if ( $cat_main ) : ?>
					<span>/</span><a href="<?php echo esc_url( get_term_link( $cat_main ) ); ?>"><?php echo esc_html( $cat_main->name ); ?></a>
				<?php endif; ?>
				<span>/</span><strong><?php the_title(); ?></strong>
			</nav>

			<div class="product-hero-box">
				<div>
					<div class="gallery-main">
						<?php if ( ! empty( $gallery_raw ) ) : ?>
							<img id="seetechHeroImg" src="<?php echo esc_url( wp_get_attachment_image_url( $gallery_raw[0], 'large' ) ); ?>" alt="<?php the_title_attribute(); ?>">
						<?php else : ?>
							<div style="text-align:center;">
								<div style="color:var(--orange);font-weight:800;"><?php echo esc_html( $brand_name ); ?></div>
								<div style="font-size:20px;font-weight:800;margin-top:6px;"><?php echo esc_html( $sku ); ?></div>
							</div>
						<?php endif; ?>
					</div>
					<?php if ( count( $gallery_raw ) > 1 ) : ?>
						<div class="gallery-thumbs">
							<?php foreach ( array_slice( $gallery_raw, 0, 6 ) as $i => $att_id ) : $u = wp_get_attachment_image_url( $att_id, 'large' ); ?>
								<button type="button" class="gallery-thumb <?php echo 0 === $i ? 'active' : ''; ?>" onclick="document.getElementById('seetechHeroImg').src='<?php echo esc_url( $u ); ?>';document.querySelectorAll('.gallery-thumb').forEach(b=>b.classList.remove('active'));this.classList.add('active');">
									<img src="<?php echo esc_url( wp_get_attachment_image_url( $att_id, 'thumbnail' ) ?: $u ); ?>" alt="Thumbnail #<?php echo $i + 1; ?>">
								</button>
							<?php endforeach; ?>
						</div>
					<?php endif; ?>
				</div>

				<div>
					<div class="badges-row">
						<span class="badge-brand"><?php echo esc_html( $brand_name ); ?></span>
						<span class="badge-sku">Model: <?php echo esc_html( $sku ); ?></span>
						<span class="badge-stock"><?php echo esc_html( 'OUT_OF_STOCK' === $stock ? 'Hết hàng' : 'Sẵn sàng báo giá' ); ?></span>
					</div>

					<h1 class="product-title"><?php the_title(); ?></h1>

					<div class="quote-price-box">
						<?php
						$price = get_post_meta( $pid, '_seetech_price', true );
						$cprice = get_post_meta( $pid, '_seetech_contact_price', true );
						if ( ! $cprice && is_numeric( $price ) && (float) $price > 0 ) :
							?>
							<div class="price-lg"><?php echo esc_html( number_format( (float) $price, 0, ',', '.' ) ); ?> đ</div>
						<?php else : ?>
							<div class="price-lg">Liên hệ Báo giá Dự án B2B</div>
							<p style="margin:4px 0 0;font-size:12px;color:#555;">Hỗ trợ tư vấn kỹ thuật hệ thống và chiết khấu dự án cho đài truyền hình, đơn vị sản xuất.</p>
						<?php endif; ?>
					</div>

					<?php if ( $highlights ) : ?>
						<ul style="margin:12px 0 18px;padding-left:18px;font-size:13px;">
							<?php foreach ( array_filter( array_map( 'trim', explode( '|', $highlights ) ) ) as $hl ) : ?>
								<li style="margin-bottom:4px;"><?php echo esc_html( $hl ); ?></li>
							<?php endforeach; ?>
						</ul>
					<?php endif; ?>

					<div style="display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin-top:16px;">
						<label style="font-size:12px;font-weight:700;">Số lượng:
							<input id="seetechDetailQty" type="number" min="1" value="1" style="width:68px;padding:8px;border:1px solid var(--border);border-radius:4px;margin-left:4px;">
						</label>
						<button
							type="button"
							class="btn btn-primary js-add-rfq"
							data-use-detail-qty="1"
							data-slug="<?php echo esc_attr( get_post_field( 'post_name', $pid ) ); ?>"
							data-name="<?php echo esc_attr( get_the_title() ); ?>"
							data-model="<?php echo esc_attr( $sku ); ?>"
							data-brand="<?php echo esc_attr( $brand_name ); ?>"
						>
							+ Thêm vào Giỏ Báo Giá (RFQ)
						</button>
						<a class="btn btn-outline" href="<?php echo esc_url( home_url( '/contact/' ) ); ?>" style="color:var(--ink);">Liên hệ Kỹ sư</a>
					</div>
				</div>
			</div>

			<!-- 3 Tabs: Specifications / Full Description / PDF Datasheets -->
			<div class="tabs-container">
				<div class="tabs-nav">
					<button type="button" class="tab-btn <?php echo ! empty( $specs ) ? 'active' : ''; ?>" onclick="seetechSwitchTab('specs', this)">Thông số kỹ thuật (<?php echo count( $specs ); ?>)</button>
					<button type="button" class="tab-btn <?php echo empty( $specs ) ? 'active' : ''; ?>" onclick="seetechSwitchTab('desc', this)">Mô tả chi tiết</button>
					<button type="button" class="tab-btn" onclick="seetechSwitchTab('docs', this)">Tài liệu Datasheet (<?php echo count( $pdfs ); ?>)</button>
				</div>

				<div id="tab-specs" class="tab-panel <?php echo ! empty( $specs ) ? 'active' : ''; ?>">
					<?php if ( empty( $specs ) ) : ?>
						<p>Thông số kỹ thuật đang nằm trong phần Mô tả chi tiết hoặc quý khách vui lòng liên hệ kỹ sư SEETECH để nhận Datasheet gốc.</p>
					<?php else : ?>
						<?php foreach ( $specs as $t_idx => $tbl ) : ?>
							<h3 style="margin:0 0 8px;font-size:14px;">Bảng thông số #<?php echo $t_idx + 1; ?></h3>
							<table class="spec-table">
								<tbody>
								<?php foreach ( (array) $tbl as $row ) : ?>
									<?php if ( is_array( $row ) && count( $row ) >= 2 ) : ?>
										<tr>
											<td><?php echo esc_html( (string) $row[0] ); ?></td>
											<td><?php echo esc_html( implode( ' | ', array_slice( $row, 1 ) ) ); ?></td>
										</tr>
									<?php endif; ?>
								<?php endforeach; ?>
								</tbody>
							</table>
						<?php endforeach; ?>
					<?php endif; ?>
				</div>

				<div id="tab-desc" class="tab-panel <?php echo empty( $specs ) ? 'active' : ''; ?>">
					<div class="entry-content"><?php the_content(); ?></div>
				</div>

				<div id="tab-docs" class="tab-panel">
					<?php if ( empty( $pdfs ) ) : ?>
						<p>Chưa có file Datasheet PDF đính kèm trực tiếp cho model này. Quý khách vui lòng gửi RFQ để nhận bộ catalog đầy đủ.</p>
					<?php else : ?>
						<ul>
							<?php foreach ( $pdfs as $doc ) : ?>
								<li><a href="<?php echo esc_url( $doc['url'] ?? '#' ); ?>" target="_blank" rel="noopener noreferrer" style="color:var(--orange);font-weight:700;"><?php echo esc_html( $doc['title'] ?? 'Tải Datasheet PDF' ); ?> &rarr;</a></li>
							<?php endforeach; ?>
						</ul>
					<?php endif; ?>
				</div>
			</div>

			<!-- Related Products -->
			<?php
			$related_args = array(
				'post_type'      => 'seetech_product',
				'posts_per_page' => 4,
				'post__not_in'   => array( $pid ),
			);
			if ( $cat_main ) {
				$related_args['tax_query'] = array(
					array(
						'taxonomy' => 'seetech_category',
						'field'    => 'term_id',
						'terms'    => $cat_main->term_id,
					),
				);
			}
			$related = new WP_Query( $related_args );
			if ( $related->have_posts() ) :
				?>
				<div class="section-title">
					<h2>Thiết bị cùng Danh mục</h2>
				</div>
				<div class="grid">
					<?php while ( $related->have_posts() ) : $related->the_post(); seetech_render_product_card( get_the_ID() ); endwhile; wp_reset_postdata(); ?>
				</div>
			<?php endif; ?>
		</div>
	</main>
	<script>
	function seetechSwitchTab(name, btn) {
		document.querySelectorAll('.tab-panel').forEach(function(p){ p.classList.remove('active'); });
		document.querySelectorAll('.tab-btn').forEach(function(b){ b.classList.remove('active'); });
		var t = document.getElementById('tab-' + name);
		if (t) t.classList.add('active');
		if (btn) btn.classList.add('active');
	}
	</script>
<?php endwhile; ?>
<?php get_footer(); ?>
