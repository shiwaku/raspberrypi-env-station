<script lang="ts">
	import { onMount } from 'svelte';
	import { isAirportCode, AIRPORTS } from '#lib/airport/airports.ts';
	import AirportBoard from '#lib/airport/AirportBoard.svelte';
	import CameraBoard from '#lib/CameraBoard.svelte';
	import GnssBoard from '#lib/GnssBoard.svelte';
	import { AirportLive, DEFAULT_INTERVAL_S, pollMs } from '#lib/airport/live.svelte.ts';
	import { airportNotices } from '#lib/airport/notices.ts';
	import {
		fetchAircraftIndex,
		fetchConfig,
		fetchGnss,
		fetchLatest,
		fetchQzss,
		fetchSeries,
		fetchTransit,
		fetchVersion,
		fetchWeather,
		type DashboardConfig,
		type Gnss,
		type Latest,
		type Point,
		type Qzss,
		type Transit,
		type WeatherResponse
	} from '#lib/api.ts';
	import {
		CO2_LIMIT,
		CO2_STATUS,
		co2Level,
		HUMIDITY_RANGE,
		inRange,
		LEVEL_TEXT,
		TEMP_RANGE
	} from '#lib/co2.ts';
	import LineChart from '#lib/LineChart.svelte';
	import { buildNotices } from '#lib/notices.ts';
	import OfficesMap from '#lib/OfficesMap.svelte';
	import Ticker from '#lib/Ticker.svelte';
	import { transitNotices } from '#lib/transit.ts';
	import TransitBoard from '#lib/TransitBoard.svelte';
	import { weatherNotices } from '#lib/weather.ts';

	const LATEST_INTERVAL_MS = 30_000;
	const SERIES_INTERVAL_MS = 5 * 60_000;
	const STALE_MS = 5 * 60_000; // これより古い値しか無ければ「受信なし」と出す
	const TRANSIT_INTERVAL_MS = 60_000; // サーバー側が ODPT から 5 分ごとに取り直す
	const PAGE_MS = 20_000; // 表示板のページを切り替える間隔
	const WEATHER_INTERVAL_MS = 2 * 60_000; // サーバー側が気象庁のフィードを 2 分ごとに見る
	const QZSS_INTERVAL_MS = 30_000; // 災危通報は届いたらすぐ出したいので短め（手元のファイルを読むだけ）
	const GNSS_INTERVAL_MS = 10_000; // 衛星の様子（受信機の要約は 5 秒ごとに書かれる）
	const VERSION_INTERVAL_MS = 2 * 60_000; // 画面の作り直しや設定の変更に気づくまでの間隔
	// 画面は 1920×1080 を基準に組み、ウィンドウに合わせて拡大・縮小する。
	// ウィンドウの縦横比が 16:9 と違うときは、余る向きに広げて画面いっぱいに出す（地図が伸びる）
	const BASE_W = 1920;
	const BASE_H = 1080;

	let config = $state<DashboardConfig | null>(null);
	let latest = $state<Latest | null>(null);
	let co2Series = $state<Point[]>([]);
	let now = $state(Date.now());
	let innerWidth = $state(BASE_W);
	let innerHeight = $state(BASE_H);
	let scale = $derived(Math.min(innerWidth / BASE_W, innerHeight / BASE_H));
	let W = $derived(innerWidth / scale);
	let H = $derived(innerHeight / scale);
	let error = $state<string | null>(null);
	let transit = $state<Transit>({ enabled: false });
	let qzss = $state<Qzss>({ enabled: false });
	let gnss = $state<Gnss>({ enabled: false });
	let weather = $state<WeatherResponse>({ offices: {}, fetched_at: null, error: null });
	// 空港のまわりの機体。設定のある空港だけ。ページが隠れていても取り続ける
	let airports = $state<AirportLive[]>([]);
	// ?page=transit・?page=airport でそのページから始める（表示の確認用）
	let startPage = new URLSearchParams(location.search).get('page');
	let pageIndex = $state(0);

	let stale = $derived(!latest?.ts || now - Date.parse(latest.ts) > STALE_MS);
	let co2 = $derived(stale ? null : (latest?.co2_ppm ?? null));
	let temp = $derived(stale ? null : (latest?.temperature_c ?? null));
	let humidity = $derived(stale ? null : (latest?.humidity_pct ?? null));
	// 表示板のページ：室内環境と、設定があれば運行状況
	type Page = 'env' | 'transit' | 'airport' | 'camera' | 'gnss';
	let pages = $derived<Page[]>([
		'env',
		...(transit.enabled ? (['transit'] as const) : []),
		...(airports.length ? (['airport'] as const) : []),
		...(config?.cameras?.length ? (['camera'] as const) : []),
		...(gnss.enabled ? (['gnss'] as const) : [])
	]);
	// 固定したページ。null なら自動で切り替える。ブラウザを開き直しても残す
	const PIN_KEY = 'env-dashboard:pinned-page';
	let pinned = $state<Page | null>(localStorage.getItem(PIN_KEY) as Page | null);
	let page = $derived(
		pinned && pages.includes(pinned) ? pinned : pages[pageIndex % pages.length]!
	);
	// ページごとの見出し・説明・右上の名前
	let PAGE_TITLE = $derived<Record<Page, { title: string; note: string; tab: string }>>({
		env: {
			title: `${config?.station?.name ?? ''}${config?.station?.name ? 'の' : ''}室内の空気`,
			note: 'センサーで測った CO₂・室温・湿度',
			tab: '室内'
		},
		transit: {
			title: '飛行機と地下鉄の運行状況',
			note: 'これから出る便と、地下鉄の遅れ',
			tab: '運行'
		},
		airport: {
			title: '空港のまわりを飛ぶ飛行機',
			note: 'いま飛んでいる機体の位置',
			tab: '空港'
		},
		camera: {
			title: 'オフィスのまわりのライブカメラ',
			note: 'いまの街のようす（YouTube のライブ配信）',
			tab: 'カメラ'
		},
		gnss: {
			title: 'GNSS の受信のようす',
			note: '受信機に見えている衛星と、求めた位置',
			tab: '衛星'
		}
	});
	// ページは PAGE_MS ごとに自動で切り替える。名前を押すとそのページで固定し、「自動」で戻す
	let pageTimer: ReturnType<typeof setTimeout> | undefined;
	function schedulePage(ms: number) {
		clearTimeout(pageTimer);
		pageTimer = setTimeout(() => {
			pageIndex += 1;
			schedulePage(PAGE_MS);
		}, ms);
	}
	function pinPage(p: Page) {
		pinned = p;
		localStorage.setItem(PIN_KEY, p);
	}
	function unpin() {
		pageIndex = Math.max(0, pages.indexOf(page)); // いまのページから続ける
		pinned = null;
		localStorage.removeItem(PIN_KEY);
		schedulePage(PAGE_MS);
	}
	$effect(() => {
		const i = pages.indexOf(startPage as Page);
		if (i > 0) {
			pageIndex = i;
			startPage = null;
		}
	});
	const hm = (iso: string) =>
		new Date(iso).toLocaleTimeString('ja-JP', { hour: '2-digit', minute: '2-digit' });
	let notices = $derived([
		// みちびき災危通報（拠点に関係するもの）を先頭に赤で
		...(qzss.enabled
			? qzss.notices.map((n) => ({
					text: `みちびき災危通報（${hm(n.received)} 受信）：${n.title}　${n.summary}`,
					tone: 'red' as const
				}))
			: []),
		...weatherNotices(weather.offices),
		...buildNotices(latest, stale, error),
		...(transit.enabled
			? transitNotices(transit.flights, transit.trains, transit.airports, transit.routes)
			: []),
		...airportNotices(
			airports.map((a) => ({
				name: a.airport.name,
				polled: a.polled,
				stale: a.stale(now),
				flow: a.flowTrack
			})),
			now
		)
	]);

	async function refreshWeather() {
		try {
			weather = await fetchWeather();
		} catch (e) {
			error = String(e);
		}
	}

	async function refreshGnss() {
		try {
			gnss = await fetchGnss();
		} catch (e) {
			error = String(e);
		}
	}

	async function refreshQzss() {
		try {
			qzss = await fetchQzss();
		} catch (e) {
			error = String(e);
		}
	}

	async function refreshTransit() {
		try {
			transit = await fetchTransit();
		} catch (e) {
			error = String(e);
		}
	}

	async function refreshLatest() {
		try {
			latest = await fetchLatest();
			error = null;
		} catch (e) {
			error = String(e);
		}
	}

	async function refreshSeries() {
		try {
			co2Series = await fetchSeries('co2_ppm', 24);
		} catch (e) {
			error = String(e);
		}
	}

	// 開いたときの版。web/build を作り直したり、設定を変えてサーバーを起動し直したりすると変わるので、
	// そのときはページを読み直す（表示板では誰も F5 を押さないため）。
	// サーバーに届かないときは何もせず次を待つ。固定したページとカメラの選択は localStorage に残る
	let version: string | null = null;
	async function checkVersion() {
		let v: string;
		try {
			v = await fetchVersion();
		} catch {
			return;
		}
		if (version === null) version = v;
		else if (v !== version) location.reload();
	}

	function refreshAircraft() {
		for (const a of airports) a.poll();
	}

	onMount(() => {
		let aircraftTimer: ReturnType<typeof setInterval> | undefined;
		let unmounted = false;
		fetchAircraftIndex()
			.then((idx) => {
				if (!idx.enabled || unmounted) return;
				// サーバーが取り直す間隔に合わせて、問い合わせの間隔と「受信なし」の判定を変える
				const intervalS = idx.interval_s ?? DEFAULT_INTERVAL_S;
				airports = idx.airports
					.filter(isAirportCode)
					.map((c) => new AirportLive(AIRPORTS[c], intervalS));
				refreshAircraft();
				aircraftTimer = setInterval(refreshAircraft, pollMs(intervalS));
			})
			.catch((e) => (error = String(e)));
		fetchConfig()
			.then((c) => (config = c))
			.catch((e) => (error = String(e)));
		refreshLatest();
		refreshSeries();
		refreshTransit();
		refreshQzss();
		refreshGnss();
		refreshWeather();
		checkVersion();
		const timers = [
			setInterval(checkVersion, VERSION_INTERVAL_MS),
			setInterval(refreshWeather, WEATHER_INTERVAL_MS),
			setInterval(refreshLatest, LATEST_INTERVAL_MS),
			setInterval(refreshSeries, SERIES_INTERVAL_MS),
			setInterval(refreshTransit, TRANSIT_INTERVAL_MS),
			setInterval(refreshQzss, QZSS_INTERVAL_MS),
			setInterval(refreshGnss, GNSS_INTERVAL_MS),
			setInterval(() => (now = Date.now()), 1000)
		];
		schedulePage(PAGE_MS);
		return () => {
			unmounted = true;
			timers.forEach(clearInterval);
			clearInterval(aircraftTimer);
			clearTimeout(pageTimer);
		};
	});

	const fmt = (v: number | null, digits: number) =>
		v == null ? '—' : v.toFixed(digits);
	let time = $derived(
		new Date(now).toLocaleTimeString('ja-JP', { hour: '2-digit', minute: '2-digit' })
	);
	let date = $derived.by(() => {
		const d = new Date(now);
		const wd = d.toLocaleDateString('ja-JP', { weekday: 'short' });
		return `${d.getFullYear()}年${d.getMonth() + 1}月${d.getDate()}日(${wd})`;
	});

	// 行ごとの表示（値・単位・状態・色）
	let rows = $derived([
		{
			key: 'CO₂',
			value: co2 == null ? '—' : String(Math.round(co2)),
			unit: 'ppm',
			status: co2 == null ? '受信なし' : CO2_STATUS[co2Level(co2)],
			valueClass: co2 == null ? 'text-muted' : LEVEL_TEXT[co2Level(co2)],
			statusClass: co2 == null ? 'text-muted' : LEVEL_TEXT[co2Level(co2)],
			standard: `${CO2_LIMIT.toLocaleString()} ppm 未満`,
			big: true
		},
		{
			key: '室温',
			value: fmt(temp, 1),
			unit: '℃',
			status: temp == null ? '—' : inRange(temp, TEMP_RANGE) ? '基準内' : '基準外',
			valueClass: temp == null ? 'text-muted' : 'text-fg',
			statusClass:
				temp == null ? 'text-muted' : inRange(temp, TEMP_RANGE) ? 'text-ok' : 'text-warn',
			standard: `${TEMP_RANGE[0]}〜${TEMP_RANGE[1]} ℃`,
			big: false
		},
		{
			key: '湿度',
			value: fmt(humidity, 0),
			unit: '%',
			status: humidity == null ? '—' : inRange(humidity, HUMIDITY_RANGE) ? '基準内' : '基準外',
			valueClass: humidity == null ? 'text-muted' : 'text-fg',
			statusClass:
				humidity == null
					? 'text-muted'
					: inRange(humidity, HUMIDITY_RANGE)
						? 'text-ok'
						: 'text-warn',
			standard: `${HUMIDITY_RANGE[0]}〜${HUMIDITY_RANGE[1]} %`,
			big: false
		}
	]);

	// ?layout=side：地図を左半分に、表示板を右半分に出す（見比べ用）
	const side = new URLSearchParams(location.search).get('layout') === 'side';
	const GRID = side
		? 'grid grid-cols-[110px_1fr_70px_250px_220px] items-center px-6'
		: 'grid grid-cols-[150px_1fr_100px_270px_220px] items-center px-9';
</script>

<svelte:window bind:innerWidth bind:innerHeight />

<main
	class="relative origin-top-left overflow-hidden bg-ink"
	style:width="{W}px"
	style:height="{H}px"
	style:transform="scale({scale})"
>
	{#snippet clock()}
		<div class="flex flex-col items-end">
			<div class="flex items-baseline gap-4">
				<span class="text-[30px] font-medium text-fg">{date}</span>
				<time class="text-[64px] leading-none font-bold tabular-nums text-brand">{time}</time>
			</div>
			{#if qzss.enabled}
				<!-- みちびき災危通報を受けているか（最後に受けた時刻と、24 時間の件数） -->
				<span class="mt-1 text-[17px] text-muted"
					>みちびき災危通報　{qzss.last_received
						? `最後の通報 ${hm(qzss.last_received)}（24時間で ${qzss.count_24h} 件）`
						: '24時間 通報なし'}</span
				>
			{/if}
		</div>
	{/snippet}

	<!-- 上（?layout=side のときは左）：拠点をまとめた 1 枚の地図と、拠点ごとの天気予報 -->
	<section
		class="card absolute top-4 left-4 {side ? 'bottom-4 w-[calc(50%-24px)]' : 'right-4 bottom-[500px]'}"
	>
		{#if config}
			<OfficesMap
				offices={config.offices}
				cameras={config.cameras ?? []}
				onCamera={() => pinPage('camera')}
				{scale}
				weather={weather.offices}
				stack={side}
			/>
		{/if}
		{#if !side}
			<!-- いまの日付と時刻（地図の右上。いちばん目立つところ） -->
			<div
				class="pointer-events-none absolute top-4 right-4 rounded-[12px] bg-plate/95 px-6 py-2 shadow-[0_2px_8px_rgb(0_40_60/0.2)]"
			>
				{@render clock()}
			</div>
		{/if}
	</section>

	{#if side}
		<!-- 左右に分けるときは、日付と時刻を右の上に出す -->
		<section
			class="card absolute top-4 right-4 left-[calc(50%+8px)] flex h-[104px] items-center justify-end px-8"
		>
			{@render clock()}
		</section>
	{/if}

	<!-- 下（?layout=side のときは右）：ページを切り替える表示板 -->
	<section
		class="card absolute right-4 bottom-4 flex flex-col {side ? 'top-[136px] left-[calc(50%+8px)]' : 'left-4 h-[468px]'}"
	>
		<header class="flex items-center justify-between gap-4 border-b border-rule py-2 {side ? 'px-6' : 'px-8'}">
			<!-- 見出しと、何を出しているかの説明 -->
			<h1 class="m-0 flex items-baseline gap-5 font-bold whitespace-nowrap text-brand {side ? 'text-[28px]' : 'text-[38px]'}">
				{PAGE_TITLE[page].title}{#if !side}<small class="text-[22px] font-normal text-muted"
						>{PAGE_TITLE[page].note}</small
					>{/if}
			</h1>
			<div class="flex items-center gap-6">
				{#if pages.length > 1}
					<!-- ページの一覧。いま出しているページに色を付ける。押すとそのページで固定、「自動」で切り替えに戻る -->
					<span class="flex gap-1 rounded-full bg-head p-1" role="group" aria-label="ページ">
						<button
							type="button"
							class="cursor-pointer rounded-full py-1.5 font-medium whitespace-nowrap {side ? 'px-3 text-[20px]' : 'px-5 text-[22px]'} {pinned
								? 'text-muted hover:bg-plate'
								: 'bg-plate text-brand shadow-[0_1px_4px_rgb(0_40_60/0.2)]'}"
							aria-pressed={!pinned}
							title="{PAGE_MS / 1000} 秒ごとに切り替える"
							onclick={unpin}>{pinned || side ? '自動' : `自動 ${PAGE_MS / 1000}秒`}</button
						>
						{#each pages as p (p)}
							<button
								type="button"
								class="cursor-pointer rounded-full py-1.5 font-medium whitespace-nowrap {side ? 'px-4 text-[22px]' : 'px-6 text-[24px]'} {p === page
									? 'bg-brand text-white'
									: 'text-muted hover:bg-plate'}"
								aria-pressed={p === page}
								onclick={() => pinPage(p)}
								>{PAGE_TITLE[p].tab}{#if pinned === p}<small class="ml-1 text-[15px]">固定</small>{/if}</button
							>
						{/each}
					</span>
				{/if}
			</div>
		</header>

		<div class="relative flex min-h-0 flex-1 flex-col">
		{#if page === 'transit' && transit.enabled}
			<TransitBoard
				flights={transit.flights}
				trains={transit.trains}
				routes={transit.routes}
				airports={transit.airports}
				sources={transit.sources}
				contact={transit.contact}
				focusLabel={transit.focus_label ?? ''}
				vertical={side}
				error={transit.error}
			/>
		{:else if page === 'gnss' && gnss.enabled}
			<GnssBoard {gnss} vertical={side} />
		{:else if page === 'camera' && config?.cameras?.length}
			<CameraBoard cameras={config.cameras} active={page === 'camera'} vertical={side} />
		{:else if page === 'env'}
		<div class="grid min-h-0 flex-1 {side ? 'grid-rows-[auto_minmax(0,1fr)]' : 'grid-cols-[1fr_820px]'}">
			<div class="flex flex-col border-rule {side ? 'border-b' : 'border-r'}">
				<div class="{GRID} bg-head py-1.5 text-[22px] font-medium text-muted">
					<span>項目</span><span class="text-right">現在</span><span></span><span class="pl-9"
						>状態</span
					><span>基準<small class="ml-1 text-[16px]">（建築物衛生法）</small></span>
				</div>
				{#each rows as row, i (row.key)}
					<div
						class="{GRID} {row.big ? 'h-[118px]' : 'h-[68px]'} {i < rows.length - 1
							? 'border-b border-rule'
							: ''}"
					>
						<span class="{row.big ? 'text-[44px]' : 'text-[34px]'} font-medium">{row.key}</span>
						<span
							class="text-right leading-none font-bold tabular-nums {row.big
								? 'text-[100px]'
								: 'text-[56px]'} {row.valueClass}">{row.value}</span
						>
						<span
							class="self-end pl-3.5 text-muted {row.big
								? 'pb-[22px] text-[40px]'
								: 'pb-2.5 text-[30px]'}">{row.unit}</span
						>
						<span
							class="pl-9 font-bold {row.big ? 'text-[52px]' : 'text-[40px]'} {row.statusClass}"
							>{row.status}</span
						>
						<span class="text-[28px] font-medium text-muted tabular-nums">{row.standard}</span>
					</div>
				{/each}
			</div>

			<div class="flex min-h-0 flex-col px-9 pt-[22px] pb-[18px]">
				<div class="mb-3 flex justify-between text-[24px] font-medium text-muted">
					<span>CO₂　過去24時間（ppm）</span>
					<span
						><span class="text-ok">■</span>〜800 <span class="text-warn">■</span
						>800〜1000 <span class="text-bad">■</span>1000〜</span
					>
				</div>
				<div class="min-h-0 flex-1">
					<LineChart points={co2Series} />
				</div>
			</div>
		</div>
		{/if}
		{#if airports.length}
			<!-- 地図を作り直さないよう、隠れているあいだも置いたままにする -->
			<div class="absolute inset-0 flex flex-col bg-plate" class:invisible={page !== 'airport'}>
				<AirportBoard lives={airports} active={page === 'airport'} {now} {scale} vertical={side} />
			</div>
		{/if}
		</div>

		<Ticker {notices} />
	</section>
</main>
