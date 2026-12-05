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
	// 最寄り駅の路線（focus）は上に大きく、ほかの路線は下に 2 列で小さく並べる
	let focusRows = $derived(trains.filter((t) => t.focus).map(trainRow));
	let otherRows = $derived(trains.filter((t) => !t.focus).map(trainRow));
	// 小さい欄に収まるよう、状況を短くする（一部列車遅延 → 遅延 など）
	const short = (status: string) =>
		/見合わせ/.test(status)
			? '見合わせ'
			: /運休/.test(status)
				? '運休'
				: /遅/.test(status)
					? '遅延'
					: status.length > 4
						? '乱れ'
						: status;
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
				<div class="text-[28px] leading-[1.3] font-bold text-brand">東京の地下鉄の運行</div>
				{#if focusRows.length}
					<!-- 最寄り駅の路線：いつも出す -->
					<div class="mt-1 bg-head px-2 py-0.5 text-[20px] font-medium text-brand">
						{focusLabel || '近くの駅'}の路線
					</div>
					{#each focusRows as row (row.name)}
						<div class="flex h-10 shrink-0 items-center justify-between border-b border-rule px-2 text-[32px] font-medium">
							<span class="truncate">{row.name}</span>
							<span class="shrink-0 pl-4 {TONE[row.tone]}">{row.status}</span>
						</div>
					{/each}
				{/if}
				{#if otherRows.length}
					<!-- ほかの路線：2 列で小さく -->
					<div class="mt-1 grid grid-cols-2 gap-x-4">
						{#each otherRows as row (row.name)}
							<div class="flex h-[34px] items-center justify-between border-b border-rule px-2 text-[22px]">
								<span class="truncate">{row.name}</span>
								<span class="shrink-0 pl-2 {TONE[row.tone]}">{row.tone === 'green' ? row.status : short(row.status)}</span>
							</div>
						{/each}
					</div>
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
