<script lang="ts">
	import type { Camera } from './api.ts';

	// 表示板の「カメラ」のページ。拠点の近くの YouTube のライブ配信を並べる。
	// 動画は Pi に重いので、このページを出しているあいだだけ読みこむ（音は出さない）
	let {
		cameras,
		active,
		vertical = false
	}: {
		cameras: Camera[];
		active: boolean;
		/** 左右でなく上下に並べる（表示板が縦長のとき） */
		vertical?: boolean;
	} = $props();

	const PARAMS = 'autoplay=1&mute=1&controls=0&playsinline=1&rel=0&disablekb=1';
	const src = (c: Camera) =>
		c.youtube_video
			? `https://www.youtube.com/embed/${encodeURIComponent(c.youtube_video)}?${PARAMS}`
			: `https://www.youtube.com/embed/live_stream?channel=${encodeURIComponent(c.youtube_channel)}&${PARAMS}`;
</script>

<div class="flex min-h-0 flex-1 flex-col">
	<div
		class="grid min-h-0 flex-1"
		style:grid-template-columns={vertical ? '1fr' : `repeat(${cameras.length}, 1fr)`}
		style:grid-template-rows={vertical ? `repeat(${cameras.length}, 1fr)` : undefined}
	>
		{#each cameras as c (c.name)}
			<div
				class="flex min-h-0 gap-5 overflow-hidden border-rule p-4 {vertical
					? 'border-b last:border-b-0'
					: 'border-r last:border-r-0'}"
			>
				<div class="aspect-video h-full shrink-0 overflow-hidden rounded-[10px] bg-fg">
					{#if active}
						<iframe
							class="h-full w-full"
							src={src(c)}
							title="{c.name}のライブカメラ"
							allow="autoplay; encrypted-media"
							referrerpolicy="strict-origin-when-cross-origin"
						></iframe>
					{/if}
				</div>
				<div class="flex min-w-0 flex-col gap-1 pt-1">
					<span class="text-[38px] leading-tight font-bold text-brand">{c.name}</span>
					<span class="text-[24px] leading-snug text-fg">{c.title}</span>
					<span class="mt-auto text-[16px] text-muted">ライブ配信：{c.credit || 'YouTube'}（YouTube）</span>
				</div>
			</div>
		{/each}
	</div>
</div>
