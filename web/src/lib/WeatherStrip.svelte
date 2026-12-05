<script lang="ts">
	import type { OfficeWeather } from './api.ts';
	import { shortPeriod, warningText } from './weather.ts';

	/** 拠点 1 つぶんの気象の帯：拠点名・天気・最高／最低・降水確率・警報注意報（気象庁防災情報 XML） */
	let { name, weather }: { name: string; weather: OfficeWeather } = $props();

	let warn = $derived(warningText(weather));
	const TONE = {
		green: 'text-led-green',
		amber: 'text-led-amber',
		red: 'text-led-red',
		dim: 'text-led-dim'
	};
	const hhmm = (iso: string | null | undefined) =>
		iso ? new Date(iso).toLocaleTimeString('ja-JP', { hour: '2-digit', minute: '2-digit' }) : '';
</script>

<div class="grid h-full min-w-0 grid-cols-[104px_250px_178px_150px_1fr] bg-ink/92">
	<div class="flex flex-col items-center justify-center gap-1 border-r-2 border-[#1d1d1d] bg-plate">
		<b class="text-[30px] leading-none font-normal tracking-[0.12em] text-led-amber">{name}</b>
		<span class="text-[17px] leading-none tracking-[0.08em]">天気予報</span>
		<!-- 出典と発表時刻 -->
		<span class="font-sans text-[14px] whitespace-nowrap text-led-dim">気象庁 {hhmm(weather.forecast_time)}</span>
	</div>
	<div class="flex min-w-0 flex-col gap-0.5 overflow-hidden border-r-2 border-[#1d1d1d] px-4 py-2">
		<span class="truncate text-[20px] tracking-[0.1em] text-led-dim"
			>天気{weather.weather ? `・${weather.weather.label}` : ''}</span
		>
		<span class="truncate text-[34px] leading-tight">{weather.weather?.text ?? '—'}</span>
	</div>
	<div class="flex flex-col gap-0.5 border-r-2 border-[#1d1d1d] px-4 py-2">
		<span class="truncate text-[20px] tracking-[0.1em] text-led-dim">最高／最低</span>
		<span class="text-[36px] leading-tight tabular-nums whitespace-nowrap"
			>{weather.high?.value ?? '—'}<small class="text-[22px] text-led-dim">℃</small>
			<span class="text-led-dim">/</span>
			{weather.low?.value ?? '—'}<small class="text-[22px] text-led-dim">℃</small></span
		>
	</div>
	<div class="flex flex-col gap-0.5 border-r-2 border-[#1d1d1d] px-4 py-2">
		<span class="truncate text-[20px] tracking-[0.1em] text-led-dim">降水確率</span>
		<span class="text-[36px] leading-tight whitespace-nowrap tabular-nums"
			>{weather.pop?.value ?? '—'}<small class="text-[22px] text-led-dim">%</small>{#if weather.pop}<small
					class="ml-1 text-[16px] text-led-dim">{shortPeriod(weather.pop.label)}</small
				>{/if}</span
		>
	</div>
	<div class="flex min-w-0 flex-col gap-0.5 overflow-hidden px-4 py-2">
		<span class="truncate text-[20px] tracking-[0.1em] text-led-dim">警報・注意報</span>
		<span class="truncate text-[36px] leading-tight {TONE[warn.tone]}">{warn.text}</span>
	</div>
</div>
