<script lang="ts">
	import type { OfficeWeather } from './api.ts';
	import WeatherIcon from './WeatherIcon.svelte';
	import { shortPeriod, warningText } from './weather.ts';

	/** 拠点 1 つぶんの気象の帯：拠点名・天気・最高／最低・降水確率・警報注意報（気象庁防災情報 XML） */
	let { name, weather }: { name: string; weather: OfficeWeather } = $props();

	let warn = $derived(warningText(weather));
	// 今の時間帯から 4 つ（24 時間分）
	let blocks = $derived((weather.pop_blocks ?? []).slice(0, 4));
	// 同じ日の時間帯をまとめ、上に「今日 12/5」のように日付を出す
	let days = $derived.by(() => {
		const out: { day: string; date: string; items: typeof blocks }[] = [];
		for (const b of blocks) {
			const last = out[out.length - 1];
			if (last && last.day === b.day) last.items.push(b);
			else out.push({ day: b.day, date: b.date, items: [b] });
		}
		return out;
	});
	const TONE = {
		green: 'text-ok',
		amber: 'text-warn',
		red: 'text-bad',
		dim: 'text-muted'
	};
	const hhmm = (iso: string | null | undefined) =>
		iso ? new Date(iso).toLocaleTimeString('ja-JP', { hour: '2-digit', minute: '2-digit' }) : '';
</script>

<div class="grid h-full min-w-0 grid-cols-[104px_244px_150px_284px_1fr] bg-plate">
	<div class="flex flex-col items-center justify-center gap-1 border-r border-rule bg-brand-soft">
		<b class="text-[30px] leading-none font-bold text-brand">{name}</b>
		<span class="text-[16px] leading-none font-medium text-brand">天気予報</span>
		<!-- 出典と発表時刻 -->
		<span class="text-[13px] whitespace-nowrap text-muted">気象庁 {hhmm(weather.forecast_time)}</span>
	</div>
	<div class="flex min-w-0 items-center gap-2 overflow-hidden border-r border-rule px-3 py-2">
		{#if weather.weather}
			<WeatherIcon text={weather.weather.text} night={weather.weather.label.includes('夜')} size={44} />
		{/if}
		<div class="flex min-w-0 flex-col gap-0.5">
			<span class="truncate text-[18px] text-muted"
				>天気{weather.weather ? `・${weather.weather.label}` : ''}</span
			>
			<span class="truncate text-[26px] leading-tight font-bold">{weather.weather?.text ?? '—'}</span>
		</div>
	</div>
	<div class="flex flex-col gap-0.5 border-r border-rule px-3 py-2">
		<span class="truncate text-[18px] text-muted">最高／最低</span>
		<span class="text-[28px] leading-tight font-bold tabular-nums whitespace-nowrap"
			>{weather.high?.value ?? '—'}<small class="text-[18px] text-muted">℃</small>
			<span class="text-muted">/</span>
			{weather.low?.value ?? '—'}<small class="text-[18px] text-muted">℃</small></span
		>
	</div>
	<div class="flex flex-col border-r border-rule px-3 py-1.5">
		{#if blocks.length}
			<!-- 6 時間ごとの降水確率（今の時間帯から 24 時間分）。日ごとにまとめて日付を出す -->
			<span class="text-[15px] leading-none text-muted">降水確率</span>
			<div class="mt-1 flex">
				{#each days as d (d.day)}
					<div class="flex flex-col border-l border-rule pl-1 first:border-l-0 first:pl-0">
						<span class="text-[14px] leading-none font-medium whitespace-nowrap text-brand"
							>{d.day} <span class="tabular-nums">{d.date}</span></span
						>
						<div class="flex">
							{#each d.items as b (b.start)}
								<div class="flex w-[64px] flex-col leading-none">
									<span class="mt-1 text-[14px] text-muted tabular-nums">{b.start}-{b.end}時</span>
									<span class="mt-1 text-[26px] font-bold tabular-nums"
										>{b.value}<small class="text-[14px] font-medium text-muted">%</small></span
									>
								</div>
							{/each}
						</div>
					</div>
				{/each}
			</div>
		{:else}
			<span class="truncate text-[18px] text-muted">降水確率</span>
			<span class="text-[28px] leading-tight font-bold whitespace-nowrap tabular-nums"
				>{weather.pop?.value ?? '—'}<small class="text-[18px] text-muted">%</small>{#if weather.pop}<small
						class="ml-1 text-[16px] text-muted">{shortPeriod(weather.pop.label)}</small
					>{/if}</span
			>
		{/if}
	</div>
	<div class="flex min-w-0 flex-col gap-0.5 overflow-hidden px-3 py-2">
		<span class="truncate text-[18px] text-muted">警報・注意報</span>
		<span class="truncate text-[28px] leading-tight font-bold {TONE[warn.tone]}">{warn.text}</span>
	</div>
</div>
