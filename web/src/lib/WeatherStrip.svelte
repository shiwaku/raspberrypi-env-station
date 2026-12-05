<script lang="ts">
	import type { OfficeWeather } from './api.ts';
	import WeatherIcon from './WeatherIcon.svelte';
	import { shortPeriod, warningText } from './weather.ts';

	/** 拠点 1 つぶんの気象の帯：拠点名・天気・最高／最低・降水確率・警報注意報（気象庁防災情報 XML） */
	let { name, weather }: { name: string; weather: OfficeWeather } = $props();

	let warn = $derived(warningText(weather));
	// 帯に収まるのは 5 つまで（昼は明日の 18〜24 時が入らない）
	let blocks = $derived((weather.pop_blocks ?? []).slice(0, 5));
	const TONE = {
		green: 'text-ok',
		amber: 'text-warn',
		red: 'text-bad',
		dim: 'text-muted'
	};
	const hhmm = (iso: string | null | undefined) =>
		iso ? new Date(iso).toLocaleTimeString('ja-JP', { hour: '2-digit', minute: '2-digit' }) : '';
</script>

<div class="grid h-full min-w-0 grid-cols-[104px_236px_156px_306px_1fr] bg-plate">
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
	<div class="flex flex-col border-r border-rule px-3 py-2">
		{#if blocks.length}
			<!-- 6 時間ごとの降水確率（今の時間帯から先）。日が変わるところに「明日」と出す -->
			<span class="text-[16px] leading-none text-muted">降水確率</span>
			<div class="mt-1 flex">
				{#each blocks as b, i (`${b.day}-${b.start}`)}
					<div class="flex w-[56px] flex-col leading-none">
						<span class="h-[15px] text-[14px] font-medium text-brand"
							>{i === 0 || blocks[i - 1]!.day !== b.day ? b.day : ''}</span
						>
						<span class="mt-0.5 text-[14px] text-muted tabular-nums">{b.start}-{b.end}時</span>
						<span class="mt-1 text-[28px] font-bold tabular-nums"
							>{b.value}<small class="text-[14px] font-medium text-muted">%</small></span
						>
					</div>
				{/each}
			</div>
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
