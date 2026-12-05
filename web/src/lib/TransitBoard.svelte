<script lang="ts">
	import type { Flight, Train } from './api.ts';
	import { dataTime, flightRow, trainRow, upcoming, type Tone } from './transit.ts';

	// 表示板の「運行状況」のページ。左に地下鉄の運行情報、右に飛行機の路線ごとのこれから出る便
	let {
		flights,
		trains,
		routes,
		airports,
		sources,
		contact,
		focusLabel = '',
		error
	}: {
		flights: Flight[];
		trains: Train[];
		routes: [string, string][];
		airports: Record<string, string>;
		sources: string[];
		contact: string;
		focusLabel?: string;
		error: string | null;
	} = $props();

	const ROWS = 4;
	const TONE: Record<Tone, string> = {
		green: 'text-ok',
		amber: 'text-warn',
		red: 'text-bad',
		dim: 'text-muted',
		white: 'text-fg'
	};
	const name = (code: string) => airports[code] ?? code;
	const time = (iso: string | null) =>
		iso ? new Date(iso).toLocaleTimeString('ja-JP', { hour: '2-digit', minute: '2-digit' }) : '—';

	let tables = $derived(
		routes.map(([from, to]) => ({
			key: `${from}-${to}`,
			title: `✈ ${name(from)} → ${name(to)} の便`,
			rows: upcoming(flights, from, to, ROWS).map(flightRow)
		}))
	);
	// 最寄り駅の路線（focus）はいつも出す。ほかの路線は乱れているものだけ出し、平常の路線はまとめる
	const OTHER_ROWS = 2; // ほかの路線を 1 行ずつ出す数（表示板に収まるだけ）
	let focusRows = $derived(trains.filter((t) => t.focus).map(trainRow));
	let otherTrains = $derived(trains.filter((t) => !t.focus));
	let otherBad = $derived(otherTrains.filter((t) => t.status).map(trainRow));
	let shownBad = $derived(otherBad.slice(0, OTHER_ROWS));
	let updated = $derived(time(dataTime(flights, trains)));

	const FGRID = 'grid grid-cols-[170px_120px_120px_100px_1fr] items-center';
</script>

<div class="flex min-h-0 flex-1 flex-col">
	<div
		class="grid min-h-0 flex-1"
		style:grid-template-columns="{trains.length ? '500px ' : ''}repeat({tables.length}, 1fr)"
	>
		<!-- 左に地下鉄、右に飛行機の路線ごとの表 -->
		{#if trains.length}
			<div class="flex min-h-0 flex-col overflow-hidden border-r border-rule px-7 pt-3">
				<div class="text-[30px] leading-[1.4] font-bold text-brand">東京の地下鉄の運行</div>
				{#snippet trainLine(row: { name: string; status: string; tone: Tone }, big: boolean)}
					<div
						class="flex shrink-0 items-center justify-between border-b border-rule px-2 {big
							? 'h-12 text-[34px] font-medium'
							: 'h-11 text-[28px]'}"
					>
						<span class="truncate">{row.name}</span>
						<span class="shrink-0 pl-4 {TONE[row.tone]}">{row.status}</span>
					</div>
				{/snippet}
				{#if focusRows.length}
					<!-- 最寄り駅の路線：いつも出す -->
					<div class="mt-1 bg-head px-2 py-0.5 text-[20px] font-medium text-brand">
						{focusLabel || '近くの駅'}の路線
					</div>
					{#each focusRows as row (row.name)}
						{@render trainLine(row, true)}
					{/each}
				{/if}
				{#if otherTrains.length}
					<!-- ほかの路線：乱れているものだけ 1 行ずつ、平常の路線はまとめて 1 行 -->
					<div class="mt-2 bg-head px-2 py-0.5 text-[20px] text-muted">
						{focusRows.length ? 'ほかの路線' : '路線'}
					</div>
					{#each shownBad as row (row.name)}
						{@render trainLine(row, false)}
					{/each}
					{#if otherBad.length > shownBad.length}
						<div class="flex h-11 shrink-0 items-center justify-between border-b border-rule px-2 text-[28px]">
							<span>ほか {otherBad.length - shownBad.length} 路線</span><span class="text-warn">乱れあり</span>
						</div>
					{:else if otherTrains.length > otherBad.length}
						<div class="flex h-11 shrink-0 items-center justify-between border-b border-rule px-2 text-[28px]">
							<span>{otherBad.length ? 'そのほか ' : ''}{otherTrains.length - otherBad.length} 路線</span>
							<span class="text-ok">{otherBad.length ? '平常' : 'すべて平常'}</span>
						</div>
					{/if}
				{/if}
			</div>
		{/if}
		{#each tables as table (table.key)}
			<div class="flex min-h-0 flex-col overflow-hidden border-r border-rule px-7 pt-3 last:border-r-0">
				<div class="text-[30px] leading-[1.4] font-bold text-brand">{table.title}</div>
				<div class="{FGRID} mt-1 bg-head px-2 py-1 text-[22px] text-muted">
					<span>便名</span><span>定刻</span><span>変更</span><span>ゲート</span><span>状況</span>
				</div>
				{#each table.rows as row (row.number + row.scheduled)}
					<div class="{FGRID} h-11 shrink-0 border-b border-rule px-2 text-[30px] font-medium tabular-nums">
						<span>{row.number}</span>
						<span>{row.scheduled}</span>
						<span class="text-warn">{row.changed ?? ''}</span>
						<span class="text-muted">{row.gate}</span>
						<span class="truncate {TONE[row.tone]}">{row.status}</span>
					</div>
				{:else}
					<div class="px-2 pt-4 text-[30px] text-muted">これから出る便はありません</div>
				{/each}
			</div>
		{/each}
	</div>
	<!-- ODPT の規約で出す：出典・データの時刻・正確性を保証しないこと・問い合わせ先 -->
	<div class="shrink-0 truncate border-t border-rule px-8 py-1.5 text-[16px] text-muted">
		{#if error && !flights.length && !trains.length}
			<span class="text-warn">運行状況を取得できません。</span>
		{/if}
		データ：公共交通オープンデータセンター（{sources.join('・')}）　{updated} 時点　正確性・完全性は保証されません{contact
			? `　お問い合わせ：${contact}`
			: ''}
	</div>
</div>
