<script lang="ts">
	import {
		AttributionControl,
		LngLatBounds,
		Map as MapLibreMap,
		type GeoJSONSource
	} from 'maplibre-gl';
	import { onMount } from 'svelte';
	import { photoStyle } from '../basemap.ts';
	import { phaseOf, type Aircraft } from './aircraft.ts';
	import { COUNT_RADIUS_KM, type AirportLive } from './live.svelte.ts';
	import { PHASE_COLOR } from './phase.ts';

	let {
		live,
		active,
		scale = 1
	}: {
		live: AirportLive;
		/** 表示板でこのページが出ているか。隠れているあいだは描き直さない */
		active: boolean;
		scale?: number;
	} = $props();

	let container: HTMLDivElement;
	let map: MapLibreMap | undefined;
	let loaded = $state(false);

	/** 中心から km の円（経度・緯度の並び） */
	function circle(center: [number, number], km: number): [number, number][] {
		const pts: [number, number][] = [];
		for (let i = 0; i <= 96; i++) {
			const a = (i / 96) * 2 * Math.PI;
			pts.push([
				center[0] + (km / (111.32 * Math.cos((center[1] * Math.PI) / 180))) * Math.sin(a),
				center[1] + (km / 110.57) * Math.cos(a)
			]);
		}
		return pts;
	}

	/** 前回の受信から今までの移動を、対地速度と進行方向から推し量る（最大 60 秒） */
	function extrapolate(ac: Aircraft, now: number, at: number): [number, number] {
		if (ac.onGround || ac.gs === null || ac.track === null) return [ac.lon, ac.lat];
		const dt = Math.min(60, Math.max(0, (now - at) / 1000 + (ac.seenPos ?? 0)));
		const km = (ac.gs * 1.852 * dt) / 3600;
		const r = (ac.track * Math.PI) / 180;
		return [
			ac.lon + (km * Math.sin(r)) / (111.32 * Math.cos((ac.lat * Math.PI) / 180)),
			ac.lat + (km * Math.cos(r)) / 110.57
		];
	}

	/** 機首を上（北）に向けた飛行機の形。icon-rotate で進行方向に回す */
	function planeImage(size = 48): ImageData {
		const canvas = document.createElement('canvas');
		canvas.width = canvas.height = size;
		const ctx = canvas.getContext('2d')!;
		ctx.scale(size / 32, size / 32);
		ctx.fillStyle = '#fff';
		ctx.beginPath();
		const pts = [
			[16, 2], [18, 11], [29, 17], [29, 20], [18, 17.5], [17.5, 25], [21.5, 28], [21.5, 30],
			[16, 28.8], [10.5, 30], [10.5, 28], [14.5, 25], [14, 17.5], [3, 20], [3, 17], [14, 11]
		] as const;
		ctx.moveTo(pts[0][0], pts[0][1]);
		for (const [x, y] of pts.slice(1)) ctx.lineTo(x, y);
		ctx.closePath();
		ctx.fill();
		return ctx.getImageData(0, 0, size, size);
	}

	function draw() {
		const data = live.data;
		if (!map || !loaded || !data) return;
		const now = Date.now();
		const at = data.fetchedAt ?? now;
		const colorByHex = new Map<string, string>();
		const features = data.aircraft.map((ac) => {
			const color = PHASE_COLOR[phaseOf(ac, live.airport)];
			colorByHex.set(ac.hex, color);
			return {
				type: 'Feature' as const,
				geometry: { type: 'Point' as const, coordinates: extrapolate(ac, now, at) },
				properties: { color, track: ac.track ?? 0 }
			};
		});
		(map.getSource('aircraft') as GeoJSONSource | undefined)?.setData({
			type: 'FeatureCollection',
			features
		});
		(map.getSource('trails') as GeoJSONSource | undefined)?.setData({
			type: 'FeatureCollection',
			features: [...live.trails]
				.filter(([, pts]) => pts.length >= 2)
				.map(([hex, pts]) => ({
					type: 'Feature' as const,
					geometry: { type: 'LineString' as const, coordinates: pts.map((x) => x.p) },
					properties: { color: colorByHex.get(hex) ?? '#8a979e' }
				}))
		});
	}

	$effect(() => {
		map?.setPixelRatio(window.devicePixelRatio * scale);
	});

	// 取り直したとき・ページが出たときに描き直し、出ているあいだは 1 秒ごとに機体を進める
	$effect(() => {
		void live.version;
		if (!active || !loaded) return;
		draw();
		const timer = setInterval(draw, 1000);
		return () => clearInterval(timer);
	});

	// 地図に出す範囲（空港の中心から半径 km）。空港と滑走路が見えるよう、数える範囲（50km）より寄せる
	const VIEW_KM = 18;

	onMount(() => {
		const ring = circle(live.airport.center, COUNT_RADIUS_KM);
		const view = circle(live.airport.center, VIEW_KM);
		const bounds = view.reduce((b, p) => b.extend(p), new LngLatBounds(view[0], view[0]));
		const m = (map = new MapLibreMap({
			container,
			bounds,
			fitBoundsOptions: { padding: 6 },
			interactive: false, // 大型モニターに映すだけで、操作はしない
			attributionControl: false,
			// 画面全体を CSS で拡大するので、その分だけ細かく描いてぼやけないようにする
			pixelRatio: window.devicePixelRatio * scale,
			style: photoStyle()
		}));
		m.addControl(new AttributionControl({ compact: false }), 'bottom-right');
		// 表示板の大きさが決まってから（・変わったら）円がちょうど収まるよう合わせ直す
		const fit = () => m.fitBounds(bounds, { padding: 6, animate: false });
		m.on('resize', fit);
		m.on('load', () => {
			fit();
			m.addImage('plane', planeImage(), { sdf: true });
			m.addSource('range', {
				type: 'geojson',
				data: { type: 'Feature', geometry: { type: 'LineString', coordinates: ring }, properties: {} }
			});
			m.addLayer({
				id: 'range',
				type: 'line',
				source: 'range',
				// 空中写真の上でも見えるよう、円・滑走路は白、機体は白で縁取る
				paint: { 'line-color': '#ffffff', 'line-opacity': 0.8, 'line-width': 2, 'line-dasharray': [2, 2] }
			});
			m.addSource('runways', {
				type: 'geojson',
				data: {
					type: 'FeatureCollection',
					features: live.airport.runways.map((rw) => ({
						type: 'Feature',
						geometry: { type: 'LineString', coordinates: rw.path },
						properties: {}
					}))
				}
			});
			m.addLayer({
				id: 'runways',
				type: 'line',
				source: 'runways',
				paint: { 'line-color': '#ffffff', 'line-width': 3 }
			});
			m.addSource('trails', { type: 'geojson', data: { type: 'FeatureCollection', features: [] } });
			m.addLayer({
				id: 'trails',
				type: 'line',
				source: 'trails',
				paint: { 'line-color': ['get', 'color'], 'line-width': 3, 'line-opacity': 0.8 }
			});
			m.addSource('aircraft', {
				type: 'geojson',
				data: { type: 'FeatureCollection', features: [] }
			});
			m.addLayer({
				id: 'aircraft',
				type: 'symbol',
				source: 'aircraft',
				layout: {
					'icon-image': 'plane',
					'icon-size': 0.6,
					'icon-rotate': ['get', 'track'],
					'icon-rotation-alignment': 'map',
					'icon-allow-overlap': true
				},
				paint: { 'icon-color': ['get', 'color'], 'icon-halo-color': '#ffffff', 'icon-halo-width': 2 }
			});
			loaded = true;
		});
		return () => m.remove();
	});
</script>

<div bind:this={container} class="h-full w-full bg-ink"></div>
