import type { Camera } from './api.ts';

// 拠点（name）ごとに選んだカメラ。表示板のカメラのページと拠点の地図で同じものを使う。
// ブラウザを開き直しても残す
const KEY = 'env-dashboard:camera';

function load(): Record<string, string> {
	try {
		const v: unknown = JSON.parse(localStorage.getItem(KEY) ?? '{}');
		return v && typeof v === 'object' ? (v as Record<string, string>) : {};
	} catch {
		return {};
	}
}

/** 拠点の名前 → 選んだカメラの ID */
export const chosen = $state<Record<string, string>>(load());

/** 設定に書いた ID（動画 ID か、無ければチャンネル ID）。カメラを見分けるのに使う */
export const cameraId = (c: Camera) => c.youtube_video || c.youtube_channel;

export function chooseCamera(c: Camera) {
	chosen[c.name] = cameraId(c);
	localStorage.setItem(KEY, JSON.stringify(chosen));
}

/** その拠点でいま映すカメラ。選んでいなければ（選んだカメラが設定から消えていれば）最初の 1 つ */
export function currentCamera(cameras: Camera[], name: string): Camera | undefined {
	const list = cameras.filter((c) => c.name === name);
	return list.find((c) => cameraId(c) === chosen[name]) ?? list[0];
}
