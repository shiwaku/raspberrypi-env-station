<script lang="ts">
	import type { OfficeWeather } from './api.ts';
	import WeatherIcon from './WeatherIcon.svelte';
	import { shortPeriod, warningText } from './weather.ts';

	/** 拠点 1 つぶんの気象の帯：拠点名・天気・最高／最低・降水確率・警報注意報（気象庁防災情報 XML） */
	let { name, weather }: { name: string; weather: OfficeWeather } = $props();

	let warn = $derived(warningText(weather));
	const TONE = {
		green: 'text-ok',
		amber: 'text-warn',
		red: 'text-bad',
		dim: 'text-muted'
	};
	const hhmm = (iso: string | null | undefined) =>
		iso ? new Date(iso).toLocaleTimeString('ja-JP', { hour: '2-digit', minute: '2-digit' }) : '';
</script>

<div class="grid h-full min-w-0 grid-cols-[104px_268px_172px_204px_1fr] bg-plate">
	<div class="flex flex-col items-center justify-center gap-1 border-r border-rule bg-brand-soft">
		<b class="text-[30px] leading-none font-bold text-brand">{name}</b>
		<span class="text-[16px] leading-none font-medium text-brand">天気予報</span>
		<!-- 出典と発表時刻 -->
		<span class="text-[13px] whitespace-nowrap text-muted">気象庁 {hhmm(weather.forecast_time)}</span>
	</div>
	<div class="flex min-w-0 items-center gap-2.5 overflow-hidden border-r border-rule px-3 py-2">
		{#if weather.weather}
			<WeatherIcon text={weather.weather.text} night={weather.weather.label.includes('夜')} />
		{/if}
		<div class="flex min-w-0 flex-col gap-0.5">
			<span class="truncate text-[20px] text-muted"
				>天気{weather.weather ? `・${weather.weather.label}` : ''}</span
			>
			<span class="truncate text-[30px] leading-tight font-bold">{weather.weather?.text ?? '—'}</span>
		</div>
	</div>
	<div class="flex flex-col gap-0.5 border-r border-rule px-4 py-2">
		<span class="truncate text-[20px] text-muted">最高／最低</span>
		<span class="text-[32px] leading-tight font-bold tabular-nums whitespace-nowrap"
			>{weather.high?.value ?? '—'}<small class="text-[22px] text-muted">℃</small>
			<span class="text-muted">/</span>
			{weather.low?.value ?? '—'}<small class="text-[22px] text-muted">℃</small></span
		>
	</div>
	<div class="flex flex-col gap-0.5 border-r border-rule px-4 py-2">
		{#if weather.pop_halves}
			{@const ph = weather.pop_halves}
			<!-- 午前・午後の降水確率（午後が終わったら明日の分） -->
			<span class="truncate text-[20px] text-muted">降水確率・{ph.day}</span>
			<span class="flex items-baseline gap-2 text-[30px] leading-tight font-bold whitespace-nowrap tabular-nums">
				{#each [['午前', ph.am], ['午後', ph.pm]] as const as [label, v] (label)}
					<span
						><small class="mr-1 text-[16px] font-medium text-muted">{label}</small>{v ?? '—'}<small
							class="text-[18px] text-muted">{v == null ? '' : '%'}</small
						></span
					>
				{/each}
			</span>
		{:else}
			<span class="truncate text-[20px] text-muted">降水確率</span>
			<span class="text-[32px] leading-tight font-bold whitespace-nowrap tabular-nums"
				>{weather.pop?.value ?? '—'}<small class="text-[22px] text-muted">%</small>{#if weather.pop}<small
						class="ml-1 text-[16px] text-muted">{shortPeriod(weather.pop.label)}</small
					>{/if}</span
			>
		{/if}
	</div>
	<div class="flex min-w-0 flex-col gap-0.5 overflow-hidden px-4 py-2">
		<span class="truncate text-[20px] text-muted">警報・注意報</span>
		<span class="truncate text-[32px] leading-tight font-bold {TONE[warn.tone]}">{warn.text}</span>
	</div>
</div>
