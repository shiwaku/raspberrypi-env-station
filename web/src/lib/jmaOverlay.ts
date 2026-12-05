import type { Map as MapLibreMap } from 'maplibre-gl';

// 地図に重ねる気象庁のタイル（気象庁ホームページの「雨雲の動き」「今後の雪」と同じもの）。
// 時刻の一覧（targetTimes）から最新の解析値を選び、そのタイルを半透明で重ねる
export const OVERLAYS = [
	{ id: 'none', name: 'なし' },
	{ id: 'nowcast', name: '雨雲' },
	{ id: 'snowd', name: '積雪深' },
	{ id: 'snowf', name: '降雪量' }
] as const;
export type OverlayId = (typeof OVERLAYS)[number]['id'];

const BASE = 'https://www.jma.go.jp/bosai/jmatile/data';
// 気象庁ホームページの利用規約（公共データ利用規約 第1.0版）に合わせた出典。半透明にして重ねているので「加工して作成」と書く
const ATTRIBUTION =
	'出典：<a href="https://www.jma.go.jp/bosai/nowc/" target="_blank">気象庁ホームページ</a>（雨雲の動き・今後の雪）を加工して作成';

const SPEC: Record<Exclude<OverlayId, 'none'>, { kind: string; times: string; element: string; label: string }> = {
	// 高解像度降水ナウキャスト（5 分ごと、250m）
	nowcast: { kind: 'nowc', times: 'targetTimes_N1.json', element: 'hrpns', label: '雨雲（高解像度降水ナウキャスト）' },
	// 解析積雪深・解析降雪量（1 時間ごと）。降雪量は 24 時間の量
	snowd: { kind: 'snow', times: 'targetTimes.json', element: 'snowd', label: '積雪の深さ' },
	snowf: { kind: 'snow', times: 'targetTimes.json', element: 'snowf24h', label: '24時間の降雪量' }
};

const SOURCE = 'jma-overlay';

/** 気象庁の時刻（UTC の YYYYMMDDhhmmss）を Date にする */
function parseTime(t: string): Date {
	return new Date(
		Date.UTC(+t.slice(0, 4), +t.slice(4, 6) - 1, +t.slice(6, 8), +t.slice(8, 10), +t.slice(10, 12))
	);
}

export interface OverlayInfo {
	label: string;
	time: Date;
}

/**
 * 重ねるタイルを入れ替える。'none' なら外す。
 * 背景地図を切り替えるとレイヤーが消えるので、style.load のあとにも呼ぶ
 */
export async function applyOverlay(map: MapLibreMap, id: OverlayId): Promise<OverlayInfo | null> {
	if (id === 'none') {
		remove(map);
		return null;
	}
	const spec = SPEC[id];
	const res = await fetch(`${BASE}/${spec.kind}/${spec.times}`);
	if (!res.ok) throw new Error(`気象庁の時刻の一覧を取れません（${res.status}）`);
	const times: { basetime: string; validtime: string; elements: string[] }[] = await res.json();
	// 予報ではなく、最新の解析値（basetime と validtime が同じもの）
	const t = times.find((x) => x.basetime === x.validtime && x.elements.includes(spec.element));
	if (!t) throw new Error('気象庁のデータがまだありません');
	const tiles = [`${BASE}/${spec.kind}/${t.basetime}/none/${t.validtime}/surf/${spec.element}/{z}/{x}/{y}.png`];
	const info = { label: spec.label, time: parseTime(t.validtime) };
	// 時刻が変わっていなければ、重ねてあるタイルをそのまま使う（同じタイルを読み直さない）
	const current = map.getSource(SOURCE) as { tiles?: string[] } | undefined;
	if (current?.tiles?.[0] === tiles[0] && map.getLayer(SOURCE)) return info;
	remove(map);
	// 気象庁のタイルはズーム 5 以下だと空なので、tileSize を 128 と小さく見せて、
	// 日本全体を見ているときも 1 段細かい（ズーム 6 以上の）タイルを読ませる
	map.addSource(SOURCE, { type: 'raster', tiles, tileSize: 128, minzoom: 6, maxzoom: 10, attribution: ATTRIBUTION });
	map.addLayer({ id: SOURCE, type: 'raster', source: SOURCE, paint: { 'raster-opacity': 0.75 } });
	return info;
}

function remove(map: MapLibreMap) {
	if (map.getLayer(SOURCE)) map.removeLayer(SOURCE);
	if (map.getSource(SOURCE)) map.removeSource(SOURCE);
}
