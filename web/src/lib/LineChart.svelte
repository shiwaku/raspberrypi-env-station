<script lang="ts">
	import type { Point } from './api.ts';
	import { CO2_LIMIT, CO2_WATCH } from './co2.ts';

	// CO2 の過去 24 時間の折れ線グラフ。地の色で「良好・やや高め・要換気」の範囲を分ける
	let { points, hours = 24 }: { points: Point[]; hours?: number } = $props();

	const HOUR = 3600_000;
	const MIN = 400; // 外の空気くらい
	const GAP_MS = 15 * 60_000; // これより間があいたら線を切る（測っていなかった時間）
	const PAD = { left: 64, right: 16, top: 8, bottom: 40 };

	let width = $state(750);
	let height = $state(240);

	let now = $derived(points.length ? Date.parse(points[points.length - 1]![0]) : Date.now());
	let t0 = $derived(now - hours * HOUR);
	let data = $derived(
		points.map(([ts, v]) => ({ t: Date.parse(ts), v })).filter((p) => p.t >= t0)
	);
	// 縦軸の上は 1,500ppm。それを超えた値があれば広げる
	let max = $derived(Math.max(1500, Math.ceil((Math.max(0, ...data.map((p) => p.v)) + 50) / 100) * 100));

	let plotW = $derived(width - PAD.left - PAD.right);
	let plotH = $derived(height - PAD.top - PAD.bottom);
	const x = (t: number) => PAD.left + ((t - t0) / (hours * HOUR)) * plotW;
	const y = (v: number) => PAD.top + (1 - (Math.min(Math.max(v, MIN), max) - MIN) / (max - MIN)) * plotH;

	// 間があいたところで切った折れ線
	let paths = $derived.by(() => {
		const out: string[] = [];
		let d = '';
		let prev: number | null = null;
		for (const p of data) {
			const cmd = prev === null || p.t - prev > GAP_MS ? 'M' : 'L';
			if (cmd === 'M' && d) {
				out.push(d);
				d = '';
			}
			d += `${cmd}${x(p.t).toFixed(1)},${y(p.v).toFixed(1)}`;
			prev = p.t;
		}
		if (d) out.push(d);
		return out;
	});

	let yTicks = $derived(
		Array.from({ length: Math.floor((max - MIN) / 200) + 1 }, (_, i) => MIN + i * 200)
	);
	// 横軸は 6 時間ごとの時刻（現地時刻）。右端は「今」
	let xTicks = $derived(
		[0, 6, 12, 18].map((k) => ({
			x: x(t0 + k * HOUR),
			label: `${new Date(t0 + k * HOUR).getHours()}時`
		}))
	);
	let last = $derived(data[data.length - 1]);
</script>

<div class="h-full w-full" bind:clientWidth={width} bind:clientHeight={height}>
	<svg {width} {height} class="block">
		<!-- 地の色：良好（〜800）・やや高め（800〜1000）・要換気（1000〜） -->
		<rect x={PAD.left} y={y(CO2_WATCH)} width={plotW} height={y(MIN) - y(CO2_WATCH)} fill="var(--color-ok)" opacity="0.08" />
		<rect x={PAD.left} y={y(CO2_LIMIT)} width={plotW} height={y(CO2_WATCH) - y(CO2_LIMIT)} fill="var(--color-warn)" opacity="0.12" />
		<rect x={PAD.left} y={PAD.top} width={plotW} height={y(CO2_LIMIT) - PAD.top} fill="var(--color-bad)" opacity="0.08" />

		{#each yTicks as v (v)}
			<line x1={PAD.left} x2={width - PAD.right} y1={y(v)} y2={y(v)} stroke="var(--color-rule)" stroke-width="1" />
			<text x={PAD.left - 8} y={y(v) + 7} font-size="20" fill="var(--color-muted)" text-anchor="end">{v.toLocaleString()}</text>
		{/each}
		<!-- 基準（1,000ppm）の線 -->
		<line
			x1={PAD.left}
			x2={width - PAD.right}
			y1={y(CO2_LIMIT)}
			y2={y(CO2_LIMIT)}
			stroke="var(--color-bad)"
			stroke-width="2"
			stroke-dasharray="6 6"
		/>

		{#each paths as d (d)}
			<path {d} fill="none" stroke="var(--color-brand)" stroke-width="3.5" stroke-linejoin="round" stroke-linecap="round" />
		{/each}
		{#if last}
			<circle cx={x(last.t)} cy={y(last.v)} r="7" fill="var(--color-brand)" stroke="#fff" stroke-width="3" />
		{/if}

		{#each xTicks as t (t.x)}
			<text x={t.x} y={height - 6} font-size="22" fill="var(--color-muted)" text-anchor="middle">{t.label}</text>
		{/each}
		<text x={width - PAD.right} y={height - 6} font-size="22" fill="var(--color-brand)" font-weight="700" text-anchor="end"
			>今</text
		>
	</svg>
</div>
