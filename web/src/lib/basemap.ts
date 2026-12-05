import { setWorkerUrl, type StyleSpecification } from 'maplibre-gl';
// MapLibre 6 は Web Worker を別ファイルで読む。バンドル後も届くよう Vite に worker として出させる
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url';

setWorkerUrl(workerUrl);

// 国土地理院の地理院タイル（淡色地図）。https://maps.gsi.go.jp/development/ichiran.html
const GSI_ATTRIBUTION =
	'<a href="https://maps.gsi.go.jp/development/ichiran.html" target="_blank">地理院タイル</a>';
const TILES = 'https://cyberjapandata.gsi.go.jp/xyz/pale/{z}/{x}/{y}.png';

const GSI_OPTIMAL_ATTRIBUTION =
	'<a href="https://github.com/gsi-cyberjapan/optimal_bvmap" target="_blank">国土地理院最適化ベクトルタイル</a>';

/** 拠点の地図で切り替えられる背景地図 */
export const BASEMAPS = [
	{ id: 'pale', name: '淡色地図' },
	{ id: 'std', name: '標準地図' },
	{ id: 'photo', name: '空中写真' }
] as const;
export type BasemapId = (typeof BASEMAPS)[number]['id'];

/** 地理院タイルの画像（ラスタ）だけの地図 */
function gsiRasterStyle(layer: string, ext: 'png' | 'jpg', name: string): StyleSpecification {
	return {
		version: 8,
		sources: {
			gsi: {
				type: 'raster',
				tiles: [`https://cyberjapandata.gsi.go.jp/xyz/${layer}/{z}/{x}/{y}.${ext}`],
				tileSize: 256,
				minzoom: 2,
				maxzoom: 18,
				attribution: GSI_ATTRIBUTION.replace('地理院タイル', `地理院タイル（${name}）`)
			}
		},
		layers: [
			{ id: 'bg', type: 'background', paint: { 'background-color': '#000' } },
			{ id: 'gsi', type: 'raster', source: 'gsi' }
		]
	};
}

// 最適化ベクトルタイルの標準地図風スタイル（国土地理院が GitHub で公開）。
// スタイルはタイルを PMTiles で読むので、同じタイルの XYZ の URL に差し替える
const STD_STYLE_URL = 'https://gsi-cyberjapan.github.io/optimal_bvmap/style/std.json';
const OPTIMAL_TILES = 'https://cyberjapandata.gsi.go.jp/xyz/optimal_bvmap-v1/{z}/{x}/{y}.pbf';

/** map.setStyle に渡す引数（背景地図ごと） */
export function basemapStyle(id: BasemapId): {
	style: StyleSpecification | string;
	transformStyle?: (prev: StyleSpecification | undefined, next: StyleSpecification) => StyleSpecification;
} {
	switch (id) {
		case 'photo':
			return { style: gsiRasterStyle('seamlessphoto', 'jpg', 'シームレス空中写真') };
		case 'pale':
			return { style: gsiRasterStyle('pale', 'png', '淡色地図') };
		case 'std':
			return {
				style: STD_STYLE_URL,
				transformStyle: (_prev, next) => ({
					...next,
					sources: Object.fromEntries(
						Object.entries(next.sources).map(([k, s]) => [
							k,
							s.type === 'vector'
								? {
										type: 'vector',
										minzoom: s.minzoom,
										maxzoom: s.maxzoom,
										tiles: [OPTIMAL_TILES],
										attribution: GSI_OPTIMAL_ATTRIBUTION
									}
								: s
						])
					)
				})
			};
	}
}

/** 淡色地図の明るさを反転させた暗い背景地図。空港の地図で使う */
export function darkPaleStyle(): StyleSpecification {
	return {
		version: 8,
		sources: {
			pale: {
				type: 'raster',
				tiles: [TILES],
				tileSize: 256,
				minzoom: 2,
				maxzoom: 18,
				attribution: GSI_ATTRIBUTION
			}
		},
		layers: [
			{ id: 'bg', type: 'background', paint: { 'background-color': '#000' } },
			{
				id: 'pale',
				type: 'raster',
				source: 'pale',
				// 淡色地図の明るさを反転し（最小 > 最大）、色相を戻して暗い地図にする
				paint: {
					'raster-brightness-min': 0.74,
					'raster-brightness-max': 0,
					'raster-hue-rotate': 180,
					'raster-saturation': -0.6,
					'raster-contrast': 0.15
				}
			}
		]
	};
}
