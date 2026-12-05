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

/** 表示板の「カメラ」のページに出す YouTube のライブ配信。動画 ID かチャンネル ID のどちらか */
export interface Camera {
	name: string;
	title: string;
	youtube_video: string;
	youtube_channel: string;
	credit: string;
	/** カメラのおおよその位置。書いていなければ null（地図に印を出さない） */
	latitude: number | null;
	longitude: number | null;
}

export interface DashboardConfig {
	station: Station | null;
	offices: Office[];
	cameras?: Camera[];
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

/** GNSS の受信のようす（gnss-relay が受信機の NMEA から作る要約）。stale は受信機から届いていない */
export interface GnssSatellite {
	system: 'GPS' | 'SBAS' | 'GLONASS' | 'Galileo' | 'BeiDou' | 'QZSS' | 'NavIC';
	id: string; // G05・J02 など
	prn: number;
	elevation: number | null; // 仰角（度）
	azimuth: number | null; // 方位角（度、北から時計回り）
	snr: number | null; // 信号の強さ（dB-Hz）。追尾していなければ null
	used: boolean; // 測位に使っている
}
export interface GnssFix {
	time_utc: string | null;
	quality: number;
	label: string;
	latitude: number | null;
	longitude: number | null;
	altitude_m: number | null;
	satellites_used: number | null;
	hdop: number | null;
}
export type Gnss =
	| { enabled: false }
	| { enabled: true; stale: boolean; updated?: string; fix: GnssFix | null; satellites: GnssSatellite[] };

/** interval_s はサーバーが ADS-B を取り直す間隔（秒）。古いサーバーは返さない */
export type AircraftIndex =
	| { enabled: false }
	| { enabled: true; airports: string[]; interval_s?: number };

export type Metric = 'co2_ppm' | 'temperature_c' | 'humidity_pct';
export type Point = [ts: string, value: number];

async function getJson<T>(path: string): Promise<T> {
	const res = await fetch(path, { cache: 'no-store' });
	if (!res.ok) throw new Error(`${path}: ${res.status}`);
	return (await res.json()) as T;
}

/** 画面と設定の版。web/build を作り直したり、設定を変えてサーバーを起動し直したりすると変わる */
export const fetchVersion = () =>
	getJson<{ version: string }>('/api/version').then((body) => body.version);
export const fetchConfig = () =>getJson<DashboardConfig>('/api/config');
export const fetchLatest = () => getJson<Latest>('/api/latest');
export const fetchTransit = () => getJson<Transit>('/api/transit');
export const fetchWeather = () => getJson<WeatherResponse>('/api/weather');
export const fetchQzss = () => getJson<Qzss>('/api/qzss');
export const fetchGnss = () => getJson<Gnss>('/api/gnss');
export const fetchAircraftIndex = () => getJson<AircraftIndex>('/api/aircraft');
export const fetchAircraft = (code: string) =>
	getJson<AircraftResponse>(`/api/aircraft/${encodeURIComponent(code)}`);
export const fetchSeries = (metric: Metric, hours = 24) =>
	getJson<{ metric: Metric; points: Point[] }>(`/api/series?metric=${metric}&hours=${hours}`).then(
		(body) => body.points
	);
