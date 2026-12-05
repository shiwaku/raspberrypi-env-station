<script lang="ts">
	import type { Camera } from './api.ts';

	// 表示板の「カメラ」のページ。拠点（name）ごとに 1 つの枠を並べ、
	// 枠の中のボタンでその拠点の近くのカメラ（YouTube のライブ配信）を切り替える。
	// 動画は Pi に重いので、このページを出しているあいだ、選んだ 1 本だけ読みこむ（音は出さない）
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
	const idOf = (c: Camera) => c.youtube_video || c.youtube_channel;

	// 設定に書いた順のまま、拠点ごとにまとめる
	let groups = $derived.by(() => {
		const out: { name: string; list: Camera[] }[] = [];
		for (const c of cameras) {
			const g = out.find((x) => x.name === c.name);
			if (g) g.list.push(c);
			else out.push({ name: c.name, list: [c] });
		}
		return out;
	});

	// 拠点ごとに選んだカメラ。ブラウザを開き直しても残す
	const KEY = 'env-dashboard:camera';
	let chosen = $state<Record<string, string>>(JSON.parse(localStorage.getItem(KEY) ?? '{}'));
	function choose(name: string, c: Camera) {
		chosen[name] = idOf(c);
		localStorage.setItem(KEY, JSON.stringify(chosen));
	}
	const current = (g: { name: string; list: Camera[] }) =>
		g.list.find((c) => idOf(c) === chosen[g.name]) ?? g.list[0]!;
</script>

<div class="flex min-h-0 flex-1 flex-col">
	<div
		class="grid min-h-0 flex-1"
		style:grid-template-columns={vertical ? '1fr' : `repeat(${groups.length}, 1fr)`}
		style:grid-template-rows={vertical ? `repeat(${groups.length}, 1fr)` : undefined}
	>
		{#each groups as g (g.name)}
			{@const c = current(g)}
			<div
				class="flex min-h-0 gap-5 overflow-hidden border-rule p-4 {vertical
					? 'border-b last:border-b-0'
					: 'border-r last:border-r-0'}"
			>
				<div class="aspect-video h-full shrink-0 overflow-hidden rounded-[10px] bg-fg">
					{#if active}
						{#key idOf(c)}
							<iframe
								class="h-full w-full"
								src={src(c)}
								title="{g.name}・{c.title}のライブカメラ"
								allow="autoplay; encrypted-media"
								referrerpolicy="strict-origin-when-cross-origin"
							></iframe>
						{/key}
					{/if}
				</div>
				<div class="flex min-w-0 flex-1 flex-col gap-2">
					<span class="text-[34px] leading-tight font-bold text-brand">{g.name}</span>
					{#if g.list.length > 1}
						<!-- カメラの切り替え。いま映しているカメラに色を付ける -->
						<div class="flex flex-wrap gap-1.5" role="group" aria-label="{g.name}のカメラ">
							{#each g.list as cam (idOf(cam))}
								<button
									type="button"
									class="cursor-pointer rounded-full px-4 py-1 text-[20px] font-medium whitespace-nowrap {cam === c
										? 'bg-brand text-white'
										: 'bg-head text-fg hover:bg-rule'}"
									aria-pressed={cam === c}
									onclick={() => choose(g.name, cam)}>{cam.title || cam.name}</button
								>
							{/each}
						</div>
					{:else}
						<span class="text-[24px] leading-snug text-fg">{c.title}</span>
					{/if}
					<span class="mt-auto text-[16px] text-muted">ライブ配信：{c.credit || 'YouTube'}（YouTube）</span>
				</div>
			</div>
		{/each}
	</div>
</div>
