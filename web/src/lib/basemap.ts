import { setWorkerUrl, type StyleSpecification } from 'maplibre-gl';
// MapLibre 6 は Web Worker を別ファイルで読む。バンドル後も届くよう Vite に worker として出させる
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url';

setWorkerUrl(workerUrl);

// 国土地理院の地理院タイル（淡色地図）。https://maps.gsi.go.jp/development/ichiran.html
const GSI_ATTRIBUTION =
	'<a href="https://maps.gsi.go.jp/development/ichiran.html" target="_blank">地理院タイル</a>';
const TILES = 'https://cyberjapandata.gsi.go.jp/xyz/pale/{z}/{x}/{y}.png';

/** 淡色地図の明るさを反転させた暗い背景地図。拠点の地図と空港の地図で使う */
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
