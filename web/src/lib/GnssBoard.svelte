<script lang="ts">
	import type { Gnss, GnssSatellite } from './api.ts';

	// 表示板の「衛星」のページ。受信機に見えている衛星（空のどこにあるか、種類ごとの数）と、
	// 受信機で求めた位置を出す
	let { gnss, vertical = false }: { gnss: Gnss & { enabled: true }; vertical?: boolean } = $props();

	// 衛星の種類（並べる順）。受信機の設定で使っていない種類は「なし」と出す
	const SYSTEMS: { key: GnssSatellite['system']; name: string; color: string }[] = [
		{ key: 'GPS', name: 'GPS（アメリカ）', color: '#0a78bd' },
		{ key: 'QZSS', name: 'みちびき（日本）', color: '#c2185b' },
		{ key: 'Galileo', name: 'Galileo（欧州）', color: '#7b3fb3' },
		{ key: 'BeiDou', name: 'BeiDou（中国）', color: '#d47500' },
		{ key: 'GLONASS', name: 'GLONASS（ロシア）', color: '#2e7d32' },
		{ key: 'SBAS', name: 'SBAS（補強信号）', color: '#5f6b72' }
	];
	const COLOR = Object.fromEntries(SYSTEMS.map((s) => [s.key, s.color]));

	let sats = $derived(gnss.satellites);
	let tracked = $derived(sats.filter((s) => s.snr != null));
	let used = $derived(sats.filter((s) => s.used));
	let rows = $derived(
		SYSTEMS.map((sys) => {
			const list = sats.filter((s) => s.system === sys.key);
			return {
				...sys,
				list,
				tracked: list.filter((s) => s.snr != null).length,
				used: list.filter((s) => s.used).length
			};
		}).filter((r) => r.list.length || r.key !== 'SBAS')
	);

	// 空の図：真上が中心、外の円が地平線。北が上
	const R = 100;
	const pos = (s: GnssSatellite) => {
		const r = ((90 - (s.elevation ?? 0)) / 90) * R;
		const a = ((s.azimuth ?? 0) * Math.PI) / 180;
		return { x: r * Math.sin(a), y: -r * Math.cos(a) };
	};
	let plotted = $derived(sats.filter((s) => s.elevation != null && s.azimuth != null));

	const fmt = (v: number | null | undefined, digits: number) => (v == null ? '—' : v.toFixed(digits));
</script>

<div class="grid min-h-0 flex-1 {vertical ? 'grid-rows-[minmax(0,1fr)_auto]' : 'grid-cols-[auto_1fr]'}">
	<!-- 空の図 -->
	<div class="flex min-h-0 items-center justify-center border-rule p-3 {vertical ? 'border-b' : 'border-r'}">
		<svg viewBox="-125 -122 250 244" class="h-full max-h-full w-auto" role="img" aria-label="衛星の空の図">
			{#each [R, (R * 2) / 3, R / 3] as r (r)}
				<circle {r} fill={r === R ? '#f4f8f9' : 'none'} stroke="var(--color-rule)" stroke-width="1" />
			{/each}
			<line x1={-R} x2={R} y1="0" y2="0" stroke="var(--color-rule)" />
			<line y1={-R} y2={R} x1="0" x2="0" stroke="var(--color-rule)" />
			<text y={-R - 6} text-anchor="middle" font-size="12" font-weight="700" fill="var(--color-fg)">北</text>
			<text y={R + 15} text-anchor="middle" font-size="12" fill="var(--color-muted)">南</text>
			<text x={R + 6} y="4" font-size="12" fill="var(--color-muted)">東</text>
			<text x={-R - 6} y="4" text-anchor="end" font-size="12" fill="var(--color-muted)">西</text>
			<text x="3" y={-R / 3 + 10} font-size="7" fill="var(--color-muted)">60°</text>
			<text x="3" y={(-R * 2) / 3 + 10} font-size="7" fill="var(--color-muted)">30°</text>
			{#each plotted as s (s.id)}
				{@const p = pos(s)}
				<circle
					cx={p.x}
					cy={p.y}
					r={s.used ? 6 : 5}
					fill={s.snr == null ? '#fff' : COLOR[s.system]}
					stroke={COLOR[s.system]}
					stroke-width={s.snr == null ? 1.5 : 1}
					opacity={s.snr == null ? 0.6 : 1}
				/>
				<text x={p.x + 7.5} y={p.y + 3} font-size="7.5" font-weight="600" fill={COLOR[s.system]}>{s.id}</text>
			{/each}
		</svg>
	</div>

	<div class="flex min-h-0 min-w-0 flex-col gap-3 overflow-hidden px-6 py-3">
		{#if gnss.stale}
			<p class="m-0 text-[24px] font-bold text-warn">受信機からデータが届いていません</p>
		{/if}
		<!-- 位置と数 -->
		<div class="flex flex-wrap items-baseline gap-x-8 gap-y-1">
			<span class="text-[22px] text-muted"
				>捕捉 <b class="text-[40px] text-brand">{tracked.length}</b> 機<span class="ml-3"
					>測位に使用 <b class="text-[30px] text-fg">{used.length}</b> 機</span
				></span
			>
			{#if gnss.fix && gnss.fix.latitude != null}
				<span class="text-[22px] text-muted"
					>位置 <b class="text-[28px] text-fg tabular-nums"
						>{fmt(gnss.fix.latitude, 5)}, {fmt(gnss.fix.longitude, 5)}</b
					>
					<span class="ml-2">高さ {fmt(gnss.fix.altitude_m, 1)} m</span></span
				>
				<span class="text-[18px] text-muted">{gnss.fix.label}・HDOP {fmt(gnss.fix.hdop, 2)}</span>
			{:else}
				<span class="text-[22px] text-warn">位置はまだ求まっていません</span>
			{/if}
		</div>

		<!-- 種類ごとの衛星。塗りは測位に使っている衛星、枠だけは追尾中、薄いのは見えているだけ -->
		<div class="grid min-h-0 grid-cols-[230px_120px_1fr] content-start gap-x-4 gap-y-1.5 overflow-hidden">
			{#each rows as r (r.key)}
				<span class="flex items-center gap-2 text-[22px] font-medium whitespace-nowrap">
					<span class="inline-block h-3.5 w-3.5 rounded-full" style:background={r.color}></span>{r.name}
				</span>
				<span class="text-[22px] whitespace-nowrap tabular-nums {r.list.length ? 'text-fg' : 'text-muted'}"
					>{#if r.list.length}<b>{r.tracked}</b> 機{#if r.used}<small class="ml-1 text-[16px] text-muted"
								>（使用 {r.used}）</small
							>{/if}{:else}なし{/if}</span
				>
				<span class="flex flex-wrap gap-1">
					{#each r.list as s (s.id)}
						<span
							class="rounded-[6px] border px-1.5 text-[15px] leading-[22px] font-semibold tabular-nums"
							style:border-color={r.color}
							style:background={s.used ? r.color : 'transparent'}
							style:color={s.used ? '#fff' : r.color}
							style:opacity={s.snr == null ? 0.45 : 1}
							title={s.snr == null ? '追尾していない' : `${s.snr} dB-Hz`}>{s.id}</span
						>
					{/each}
				</span>
			{/each}
		</div>
		<p class="mt-auto mb-0 text-[16px] text-muted">
			塗りつぶしは測位に使っている衛星、枠だけは追尾している衛星、薄いのは見えているが追尾していない衛星。
			「なし」は受信機の設定で使っていない種類（MAX-M10S は同時に 4 種類まで）
		</p>
	</div>
</div>
