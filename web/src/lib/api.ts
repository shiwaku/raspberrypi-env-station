// env-dashboard（Python）の API。時刻は UTC の ISO 8601 文字列（機体の API だけ UNIX ミリ秒）。
import type { Aircraft } from './airport/aircraft.ts';

export interface Station {
	name: string;
	latitude: number;
	longitude: number;
}

/** 画面の上半分に並べる拠点（札幌・東京など） */
export interface Office {
	name: string;
	label: string;
	/** 地図の札と吹き出しに出す正式な名前。空なら name */
	title: string;
	/** 印を押したときに出す住所 */
	address: string;
	latitude: number;
	longitude: number;
	zoom: number;
}

/** 表示板の「カメラ」のページに出す YouTube のライブ配信。動画 ID とチャンネル ID の少なくともどちらか */
export interface Camera {
	name: string;
	title: string;
	youtube_video: string;
	youtube_channel: string;
	credit: string;
	/** チャンネルのいまの配信に切り替えるとき、題名に含まれているはずの言葉 */
	match: string;
	/** カメラのおおよその位置。書いていなければ null（地図に印を出さない） */
	latitude: number | null;
	longitude: number | null;
}

export interface DashboardConfig {
	station: Station | null;
	offices: Office[];
	cameras?: Camera[];
}

/**
 * カメラの配信がいま映っているか（/api/cameras）。キーは設定に書いた ID（動画 ID か、無ければチャンネル ID）。
 * video_id は埋め込みに使う動画 ID（配信をやり直して変わったら新しい ID）。status は live（配信中）・
 * offline（配信停止中）・unknown（まだ調べていない）
 */
export interface CameraStatus {
	video_id: string;
	status: 'live' | 'offline' | 'unknown';
	checked_at: string | null;
	error: string | null;
}

export interface Latest {
	ts: string | null;
	co2_ppm: number | null;
	temperature_c: number | null;
	humidity_pct: number | null;
}

/** 飛行機の出発便（ODPT の FlightInformationDeparture を整えたもの） */
export interface Flight {
	number: string;
	airline: string;
	from: string; // 空港コード（CTS など）
	to: string;
	scheduled: string | null; // 現地時刻 HH:MM
	estimated: string | null;
	actual: string | null;
	gate: string | null;
	status: string | null; // Cancelled・Departed など。定刻なら null
	status_ja: string | null;
	summary: string | null; // 出発遅れ など
	text: string | null;
	date: string | null; // dc:date
}

/** 地下鉄の運行情報。平常時は status が null */
export interface Train {
	railway: string;
	name: string;
	operator: string;
	/** いつも上に出す路線（オフィスの最寄り駅の路線など） */
	focus?: boolean;
	status: string | null;
	text: string | null;
	cause: string | null;
	date: string | null;
}

export type Transit =
	| { enabled: false }
	| {
			enabled: true;
			flights: Flight[];
			trains: Train[];
			fetched_at: string | null;
			error: string | null;
			sources: string[];
			contact: string;
			/** いつも上に出す路線の見出し（「御茶ノ水駅」など） */
			focus_label?: string;
			airports: Record<string, string>;
			routes: [string, string][];
	  };

/** 拠点の天気予報と警報・注意報（気象庁防災情報 XML）。まだ取れていない項目は null */
export interface OfficeWeather {
	weather: { text: string; label: string } | null;
	pop: { value: number; label: string } | null;
	/** 午前（6〜12 時）・午後（12〜18 時）の降水確率。過ぎた時間帯は null */
	/** 6 時間ごとの降水確率のうち、まだ終わっていない時間帯（明日の 24 時まで）。end の 24 は翌日 0 時 */
	pop_blocks?: { day: string; date: string; start: number; end: number; value: number }[];
	high: { value: number; label: string } | null;
	low: { value: number; label: string } | null;
	forecast_time?: string | null;
	warnings: { name: string; status: string; level: 'advisory' | 'warning' | 'emergency' }[] | null;
	warning_time: string | null;
}

export interface WeatherResponse {
	offices: Record<string, OfficeWeather | null>;
	fetched_at: string | null;
	error: string | null;
}

/** 空港のまわりの機体（/api/aircraft/{空港}）。japan-airport-live の API と同じ形 */
export interface AircraftResponse {
	airport: string;
	source: 'adsb.lol' | 'adsb.fi' | null; // まだ一度も取れていなければ null
	now: number | null; // データの時刻（UNIX ミリ秒）
	fetchedAt: number | null; // env-dashboard が取った時刻（UNIX ミリ秒）
	quota: { remaining: number; limit: number; resetAt: number } | null; // adsb.lol の残り
	aircraft: Aircraft[];
	error: string | null; // 最後に取れなかった理由。前の値は残っている
}

/** みちびき災危通報。notices は拠点に関係する最近の通報（新しい順） */
export type Qzss =
	| { enabled: false }
	| {
			enabled: true;
			last_received: string | null;
			count_24h: number;
			notices: { received: string; type: string; title: string; summary: string }[];
	  };

export type AircraftIndex = { enabled: false } | { enabled: true; airports: string[] };

export type Metric = 'co2_ppm' | 'temperature_c' | 'humidity_pct';
export type Point = [ts: string, value: number];

async function getJson<T>(path: string): Promise<T> {
	const res = await fetch(path, { cache: 'no-store' });
	if (!res.ok) throw new Error(`${path}: ${res.status}`);
	return (await res.json()) as T;
}

export const fetchConfig = () => getJson<DashboardConfig>('/api/config');
export const fetchLatest = () => getJson<Latest>('/api/latest');
export const fetchTransit = () => getJson<Transit>('/api/transit');
export const fetchWeather = () => getJson<WeatherResponse>('/api/weather');
export const fetchCameras = () =>
	getJson<{ cameras: Record<string, CameraStatus> }>('/api/cameras').then((b) => b.cameras);
export const fetchQzss = () => getJson<Qzss>('/api/qzss');
export const fetchAircraftIndex = () => getJson<AircraftIndex>('/api/aircraft');
export const fetchAircraft = (code: string) =>
	getJson<AircraftResponse>(`/api/aircraft/${encodeURIComponent(code)}`);
export const fetchSeries = (metric: Metric, hours = 24) =>
	getJson<{ metric: Metric; points: Point[] }>(`/api/series?metric=${metric}&hours=${hours}`).then(
		(body) => body.points
	);
