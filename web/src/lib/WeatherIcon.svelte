<script lang="ts">
	// 天気のマーク。気象庁の天気の文（「晴れ後くもり」など）から、晴れ・くもり・雨・雪を拾って描く。
	// 最初の天気を大きく、あとに変わる（時々・一時・後）天気を右下に小さく添える。
	// Pi には絵文字のフォントがないので SVG で描く
	let { text, night = false, size = 52 }: { text: string; night?: boolean; size?: number } = $props();

	type Kind = 'sun' | 'moon' | 'cloud' | 'rain' | 'snow';
	const WORDS: [RegExp, Kind][] = [
		[/晴/g, 'sun'],
		[/くもり|曇/g, 'cloud'],
		[/雨/g, 'rain'],
		[/雪/g, 'snow']
	];

	let kinds = $derived.by(() => {
		const found: { at: number; kind: Kind }[] = [];
		for (const [re, kind] of WORDS) {
			for (const m of text.matchAll(re)) found.push({ at: m.index ?? 0, kind });
		}
		found.sort((a, b) => a.at - b.at);
		const out: Kind[] = [];
		for (const f of found) {
			const k = f.kind === 'sun' && night ? 'moon' : f.kind;
			if (!out.includes(k)) out.push(k);
		}
		return out.slice(0, 2);
	});
</script>

{#snippet icon(kind: Kind, px: number)}
	<svg width={px} height={px} viewBox="0 0 48 48" aria-hidden="true">
		{#if kind === 'sun'}
			<g stroke="#f0a400" stroke-width="3.5" stroke-linecap="round">
				{#each [0, 45, 90, 135, 180, 225, 270, 315] as a (a)}
					<line x1="24" y1="4" x2="24" y2="9" transform="rotate({a} 24 24)" />
				{/each}
			</g>
			<circle cx="24" cy="24" r="10" fill="#f7b500" />
		{:else if kind === 'moon'}
			<path d="M30 8a16 16 0 1 0 10 26A13 13 0 0 1 30 8z" fill="#e8b400" />
		{:else}
			<!-- くもり・雨・雪は雲を描き、雨は雫、雪は粒を下に足す -->
			<path
				d="M14 32a8 8 0 0 1-1-15.9A11 11 0 0 1 34 13a9 9 0 0 1 1 19z"
				fill={kind === 'cloud' ? '#9aa7ae' : '#7d8b93'}
				transform={kind === 'cloud' ? 'translate(0 4)' : ''}
			/>
			{#if kind === 'rain'}
				<g stroke="#0a78bd" stroke-width="3.5" stroke-linecap="round">
					<line x1="16" y1="37" x2="14" y2="43" />
					<line x1="25" y1="37" x2="23" y2="43" />
					<line x1="34" y1="37" x2="32" y2="43" />
				</g>
			{:else if kind === 'snow'}
				<g fill="#5aa9d6">
					<circle cx="15" cy="40" r="3" />
					<circle cx="24" cy="43" r="3" />
					<circle cx="33" cy="40" r="3" />
				</g>
			{/if}
		{/if}
	</svg>
{/snippet}

{#if kinds.length}
	<span class="relative inline-block shrink-0" style:width="{size}px" style:height="{size}px">
		{@render icon(kinds[0]!, size)}
		{#if kinds[1]}
			<span
				class="absolute -right-1.5 -bottom-1.5 rounded-full bg-plate p-0.5"
				style:width="{size * 0.55}px"
				style:height="{size * 0.55}px"
			>
				{@render icon(kinds[1], size * 0.55 - 4)}
			</span>
		{/if}
	</span>
{/if}
