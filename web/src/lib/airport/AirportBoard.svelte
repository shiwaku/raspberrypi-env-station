<script lang="ts">
	import { airlineName } from './airlines.ts';
	import AirportMap from './AirportMap.svelte';
	import { COUNT_RADIUS_KM, type AirportLive } from './live.svelte.ts';
	import { PHASE_TEXT } from './phase.ts';

	// 表示板の「空港周辺」のページ。空港ごとに、地図と、着陸・離陸の機数と滑走路の使い方の推定
	let {
		lives,
		active,
		now,
		scale = 1,
		vertical = false
	}: {
		lives: AirportLive[];
		active: boolean;
		now: number;
		scale?: number;
		/** 空港を左右でなく上下に並べる（表示板が縦長のとき） */
		vertical?: boolean;
	} = $props();

	/** いちばん近くで着陸に向かっている機体 */
	const nextArrival = (live: AirportLive) => live.arriving[0];
	const hhmm = (ms: number | null | undefined) =>
		ms ? new Date(ms).toLocaleTimeString('ja-JP', { hour: '2-digit', minute: '2-digit' }) : '—';

	let updated = $derived(
		hhmm(Math.min(...lives.map((l) => l.data?.fetchedAt ?? Infinity).filter(Number.isFinite)))
	);
	let sources = $derived(
		[...new Set(lives.map((l) => l.data?.source).filter(Boolean))].join('・') || '—'
	);
</script>

<div class="flex min-h-0 flex-1 flex-col">
	<div
		class="grid min-h-0 flex-1"
		style:grid-template-columns={vertical ? '1fr' : `repeat(${lives.length}, 1fr)`}
		style:grid-template-rows={vertical ? `repeat(${lives.length}, 1fr)` : undefined}
	>
		{#each lives as live (live.airport.code)}
			{@const stale = live.stale(now)}
			<div
				class="grid min-h-0 grid-cols-[480px_1fr] overflow-hidden border-rule {vertical ? 'border-b last:border-b-0' : 'border-r last:border-r-0'}"
			>
				<div class="relative min-h-0 border-r border-rule">
					<AirportMap {live} {active} {scale} />
				</div>
				<div class="flex min-w-0 flex-col px-6 pt-2">
					<div class="flex items-baseline gap-3">
						<span class="text-[38px] font-bold text-brand">{live.airport.name}</span>
						<span class="text-[22px] text-muted">{live.airport.code}</span>
						{#if stale}
							<span class="ml-auto text-[26px] text-warn">受信なし</span>
						{/if}
					</div>
					<!-- 滑走路の使い方（直近 15 分の低空の機体から推定） -->
					<div class="truncate text-[34px] leading-tight font-medium text-fg">
						{stale ? '—' : (live.flow.name ?? '運用を判定中')}
					</div>

					<div class="mt-2 grid grid-cols-2 gap-4">
						{#each [{ key: 'arriving', label: '着陸へ' }, { key: 'departing', label: '離陸後' }] as const as c (c.key)}
							<div class="flex items-baseline gap-3">
								<span class="text-[26px] text-muted">{c.label}</span>
								<span
									class="text-[68px] leading-none font-bold tabular-nums {stale ? 'text-muted' : PHASE_TEXT[c.key]}"
									>{stale ? '—' : live.counts[c.key]}</span
								>
								<span class="text-[24px] text-muted">機</span>
							</div>
						{/each}
					</div>

					{#if !stale && nextArrival(live)}
						{@const r = nextArrival(live)!}
						<div class="mt-2 flex items-baseline gap-3 text-[32px] tabular-nums">
							<span class="shrink-0 text-[24px] text-muted">次の着陸</span>
							<span class="flex min-w-0 flex-col leading-tight">
								<span class="text-arrive">{r.flight ?? r.reg ?? r.hex}</span>
								{#if airlineName(r.flight)}
									<!-- 便名の先頭 3 文字から引いた会社名 -->
									<span class="truncate text-[20px] text-fg">{airlineName(r.flight)}</span>
								{/if}
							</span>
							<span class="ml-auto shrink-0 text-muted">{r.dist.toFixed(0)}<small class="text-[22px]">km</small></span>
						</div>
					{/if}
				</div>
			</div>
		{/each}
	</div>
	<div class="shrink-0 truncate border-t border-rule px-8 py-1.5 text-[16px] text-muted">
		航空機：{sources} の ADS-B 受信データ（adsb.lol は ODbL）　滑走路：© OpenStreetMap
		contributors　{updated} 時点　地図は空港のまわり約 18km、機数は半径{COUNT_RADIUS_KM}km の中。着陸・離陸と運用は推定で、公式の情報ではありません
	</div>
</div>
