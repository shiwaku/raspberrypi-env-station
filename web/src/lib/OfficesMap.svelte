<script lang="ts">
	import {
		AttributionControl,
		LngLatBounds,
		Map as MapLibreMap,
		Marker,
		NavigationControl,
		Popup
	} from 'maplibre-gl';
	import { onMount } from 'svelte';
	import type { Office, OfficeWeather } from './api.ts';
	import { BASEMAPS, basemapStyle, type BasemapId } from './basemap.ts';
	import { applyOverlay, OVERLAYS, type OverlayId, type OverlayInfo } from './jmaOverlay.ts';
	import WeatherStrip from './WeatherStrip.svelte';

	/**
	 * 拠点（札幌・東京など）をまとめて 1 枚の地図に出す。
	 * ドラッグ・ホイールで動かせ、拠点の印を押すとその拠点に寄る。
	 * しばらく触らないと、全部の拠点が見える位置に戻る（表示板として映しっぱなしにするため）。
	 */
	let {
		offices,
		scale = 1,
		weather = {},
		stack = false
	}: {
		offices: Office[];
		scale?: number;
		/** 気象の帯を左右に並べず、上下に重ねる（地図を左半分に出すとき） */
		stack?: boolean;
		/** 拠点名ごとの気象。null・無しの拠点は帯を出さない */
		weather?: Record<string, OfficeWeather | null>;
	} = $props();

	const STRIP_H = 100; // 気象の帯の高さ
	const MARGIN = 60; // 全体を見せるときの、拠点の印と地図の端とのすきま
	const PIN_H = 70; // ピンの高さ。上の端ではピンと名前の札が切れないよう、その分あける
	const IDLE_MS = 60_000; // これだけ触らなければ全体の位置に戻る

	let strips = $derived(
		offices.flatMap((o) => (weather[o.name] ? [{ name: o.name, weather: weather[o.name]! }] : []))
	);

	// 最初は淡色地図。?basemap=photo・?basemap=std でその地図から始める（表示の確認用）
	const startBasemap = new URLSearchParams(location.search).get('basemap');
	let basemap = $state<BasemapId>(
		BASEMAPS.find((b) => b.id === startBasemap)?.id ?? 'pale'
	);
	// 重ねる気象庁のデータ。?overlay=nowcast などでそのデータから始める（表示の確認用）
	const startOverlay = new URLSearchParams(location.search).get('overlay');
	let overlay = $state<OverlayId>(OVERLAYS.find((o) => o.id === startOverlay)?.id ?? 'none');
	let overlayInfo = $state<OverlayInfo | null>(null);
	let overlayError = $state<string | null>(null);
	const OVERLAY_REFRESH_MS = 5 * 60_000; // 雨雲は 5 分ごとに新しくなる
	let container: HTMLDivElement;
	let mapRef: MapLibreMap | undefined;
	// 背景地図の読みこみが済んだか（済むまでレイヤーを足せない）。
	// isStyleLoaded() はタイルを読みおわるまで false なので使わない
	let styleReady = false;

	async function refreshOverlay() {
		const map = mapRef;
		if (!map || !styleReady) return; // 背景地図を読みこみ中なら style.load のあとに呼ばれる
		const id = overlay;
		try {
			const info = await applyOverlay(map, id);
			if (id !== overlay) return; // 待つあいだに切り替わった
			overlayInfo = info;
			overlayError = null;
		} catch (e) {
			overlayInfo = null;
			overlayError = e instanceof Error ? e.message : String(e);
		}
	}

	// 重ねるデータを切り替えたら、すぐに入れ替える
	$effect(() => {
		void overlay;
		refreshOverlay();
	});
	let idleTimer: ReturnType<typeof setTimeout> | undefined;
	// 印を押したときに出す、拠点の名前と住所の吹き出し（1 つだけ）
	const popup = new Popup({
		anchor: 'bottom',
		offset: 72, // ピンの頭の上に出す
		closeButton: false,
		closeOnClick: true,
		maxWidth: 'none',
		className: 'office-popup'
	});

	$effect(() => {
		mapRef?.setPixelRatio(window.devicePixelRatio * scale);
	});

	// 気象の帯が出ているときは、拠点の印が帯に隠れないようにする
	let bottomPad = $derived(strips.length ? (stack ? strips.length : 1) * STRIP_H : 0);

	/** 全部の拠点が見える位置（拠点が 1 つならその拠点の縮尺） */
	function overview(animate: boolean) {
		const map = mapRef;
		if (!map || offices.length === 0) return;
		const duration = animate ? 1500 : 0;
		if (offices.length === 1) {
			const o = offices[0]!;
			map.easeTo({
				center: [o.longitude, o.latitude],
				zoom: o.zoom,
				padding: { top: 0, left: 0, right: 0, bottom: bottomPad },
				duration
			});
			return;
		}
		const bounds = new LngLatBounds();
		for (const o of offices) bounds.extend([o.longitude, o.latitude]);
		map.fitBounds(bounds, {
			padding: { top: MARGIN + PIN_H, left: MARGIN, right: MARGIN, bottom: bottomPad + MARGIN },
			duration
		});
	}

	function popupContent(o: Office): HTMLElement {
		const el = document.createElement('div');
		const title = document.createElement('b');
		title.textContent = o.title || o.name;
		el.append(title);
		if (o.address) {
			const addr = document.createElement('span');
			addr.textContent = o.address;
			el.append(addr);
		}
		return el;
	}

	function scheduleReturn() {
		clearTimeout(idleTimer);
		idleTimer = setTimeout(() => {
			popup.remove();
			overview(true);
		}, IDLE_MS);
	}

	// 背景地図を切り替える（拠点の印は DOM なので消えない）
	$effect(() => {
		const { style, transformStyle } = basemapStyle(basemap);
		if (!mapRef) return;
		styleReady = false;
		mapRef.setStyle(style, { transformStyle, diff: false });
	});

	// 拠点や帯が変わったら全体の位置を取り直す
	$effect(() => {
		void offices;
		void bottomPad;
		overview(false);
	});

	onMount(() => {
		const map = (mapRef = new MapLibreMap({
			container,
			center: [139.7, 38],
			zoom: 5,
			attributionControl: false,
			dragRotate: false, // 回すと北がわからなくなるので、平行移動と拡大・縮小だけにする
			pitchWithRotate: false,
			touchPitch: false,
			// 画面全体を CSS で拡大するので、その分だけ細かく描いてぼやけないようにする
			pixelRatio: window.devicePixelRatio * scale,
			style: { version: 8, sources: {}, layers: [] } // 背景地図は下の setStyle で入れる
		}));
		// 背景地図を切り替えると重ねたレイヤーが消えるので、読みこみ直したら重ね直す。
		// 最初の背景地図の読みこみにも間に合うよう、setStyle より先に登録する
		map.on('style.load', () => {
			styleReady = true;
			refreshOverlay();
		});
		const { style, transformStyle } = basemapStyle(basemap);
		map.setStyle(style, { transformStyle, diff: false });
		map.touchZoomRotate.disableRotation();
		map.keyboard.disableRotation();
		map.addControl(new AttributionControl({ compact: false }), 'bottom-right'); // 右上は日付と時刻
		map.addControl(new NavigationControl({ showCompass: false }), 'top-left');

		for (const o of offices) {
			const fly = (e: Event) => {
				e.stopPropagation();
				map.flyTo({ center: [o.longitude, o.latitude], zoom: o.zoom, duration: 1500 });
				popup.setLngLat([o.longitude, o.latitude]).setDOMContent(popupContent(o)).addTo(map);
				scheduleReturn();
			};
			// よくある地図のピン（MapLibre の標準の印）。先が拠点の位置を指す
			const pin = new Marker({ color: '#e53935', scale: 1.6 })
				.setLngLat([o.longitude, o.latitude])
				.addTo(map);
			pin.getElement().classList.add('office-pin');
			pin.getElement().addEventListener('click', fly);
			// 拠点の名前の札はピンの右に出す
			const label = document.createElement('button');
			label.type = 'button';
			label.className = 'office-pin office-pin-label';
			label.textContent = o.title || o.name; // 札は正式な名前（札幌本社 など）。無ければ name
			if (o.label) {
				const small = document.createElement('small');
				small.textContent = o.label;
				label.append(small);
			}
			label.addEventListener('click', fly);
			new Marker({ element: label, anchor: 'left', offset: [24, -48] })
				.setLngLat([o.longitude, o.latitude])
				.addTo(map);
		}

		overview(false);
		const overlayTimer = setInterval(refreshOverlay, OVERLAY_REFRESH_MS);
		// 人が動かしたときだけ戻るまでの時間を数え直す（自動で戻る動きでは数えない）
		map.on('movestart', (e) => {
			if (e.originalEvent) scheduleReturn();
		});
		// ウィンドウの大きさが変わったら、全体の位置を取り直す
		map.on('resize', () => overview(false));
		map.on('zoomstart', (e) => {
			if (e.originalEvent) scheduleReturn();
		});

		return () => {
			clearTimeout(idleTimer);
			clearInterval(overlayTimer);
			map.remove();
		};
	});
</script>

<div class="relative h-full w-full overflow-hidden bg-ink">
	<div bind:this={container} class="offices-map h-full w-full" style:--strip-pad="{bottomPad + 12}px"></div>

	<!-- 背景地図の切り替え（拡大・縮小のボタンの右） -->
	<div class="absolute top-4 left-[84px] flex overflow-hidden rounded-[10px] bg-plate shadow-[0_2px_8px_rgb(0_40_60/0.2)]" role="group" aria-label="背景地図">
		{#each BASEMAPS as b (b.id)}
			<button
				type="button"
				class="cursor-pointer px-4 py-2 text-[20px] font-medium {basemap === b.id
					? 'bg-brand text-white'
					: 'text-fg hover:bg-head'}"
				aria-pressed={basemap === b.id}
				onclick={() => {
					basemap = b.id;
					scheduleReturn();
				}}>{b.name}</button
			>
		{/each}
	</div>

	<!-- 重ねる気象庁のデータの切り替え（背景地図の右） -->
	<div class="absolute top-4 left-[456px] flex flex-col items-start gap-2">
		<div
			class="flex items-center overflow-hidden rounded-[10px] bg-plate shadow-[0_2px_8px_rgb(0_40_60/0.2)]"
			role="group"
			aria-label="重ねるデータ"
		>
			<span class="px-3 text-[18px] font-medium text-muted">重ねる</span>
			{#each OVERLAYS as o (o.id)}
				<button
					type="button"
					class="cursor-pointer px-4 py-2 text-[20px] font-medium {overlay === o.id
						? 'bg-brand text-white'
						: 'text-fg hover:bg-head'}"
					aria-pressed={overlay === o.id}
					onclick={() => {
						overlay = o.id;
						scheduleReturn();
					}}>{o.name}</button
				>
			{/each}
		</div>
		{#if overlay !== 'none' && (overlayInfo || overlayError)}
			<span class="rounded-[8px] bg-plate/90 px-3 py-1.5 text-[18px] shadow-[0_2px_8px_rgb(0_40_60/0.2)]">
				{#if overlayInfo}
					{overlayInfo.label}
					<b class="ml-1 text-brand"
						>{overlayInfo.time.toLocaleString('ja-JP', {
							month: 'numeric',
							day: 'numeric',
							hour: '2-digit',
							minute: '2-digit'
						})}</b
					>
				{:else}
					<span class="text-warn">{overlayError}</span>
				{/if}
			</span>
		{/if}
	</div>

	{#if strips.length}
		<!-- 気象の帯：拠点ごとに左右に並べる（stack のときは上下に重ねる） -->
		<div
			class="absolute inset-x-0 bottom-0 grid gap-px border-t border-rule bg-rule"
			style:height="{bottomPad}px"
			style:grid-template-columns={stack ? '1fr' : `repeat(${strips.length}, 1fr)`}
		>
			{#each strips as s (s.name)}
				<WeatherStrip name={s.name} weather={s.weather} />
			{/each}
		</div>
	{/if}
</div>
