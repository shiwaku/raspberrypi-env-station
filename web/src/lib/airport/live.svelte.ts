import { fetchAircraft, type AircraftResponse } from '../api.ts';
import {
	distanceKm,
	estimateFlow,
	phaseOf,
	runwayUseOf,
	type Aircraft,
	type Phase,
	type RunwayUse
} from './aircraft.ts';
import type { Airport } from './airports.ts';
import { initialFlowTrack, stepFlow, type FlowTrack } from './notices.ts';

/** 数える範囲（km）。地図にも同じ半径の円を描く */
export const COUNT_RADIUS_KM = 50;
/**
 * サーバーが ADS-B を取り直す間隔（秒）の既定。/api/aircraft が返さないときに使う。
 * adsb.lol の 1 日 500 回に収めるため、2 空港なら 6 分ごとになる
 */
export const DEFAULT_INTERVAL_S = 360;

/** 滑走路の使われ方を覚えておく時間（ms）。取り直す間隔が長くても 5 回分は覚える */
export function runwayWindowMs(intervalS: number): number {
	return Math.max(15 * 60_000, 5 * intervalS * 1000);
}

/** 航跡を残す時間（ms）。取り直す間隔が長くても 3 回分は残して線にする */
export function trailMs(intervalS: number): number {
	return Math.max(10 * 60_000, 3 * intervalS * 1000);
}

/**
 * env-dashboard からこれより長く新しい値が届かなければ「受信なし」にする（ms）。
 * 取り直す間隔の 2 回分に 1 分足す。短い間隔でも 3 分は待つ
 */
export function staleMs(intervalS: number): number {
	return Math.max(3 * 60_000, 2 * intervalS * 1000 + 60_000);
}

/**
 * 画面が env-dashboard に問い合わせる間隔（ms）。サーバーより速く聞いても意味がないので
 * 間隔に合わせるが、長い間隔でも 30 秒ごとには聞いて、新しい値をすぐ出す
 */
export function pollMs(intervalS: number): number {
	return Math.min(30_000, Math.max(10_000, intervalS * 1000));
}

export type Row = Aircraft & { phase: Phase; dist: number };

/**
 * 1 空港分の機体と、そこから推定する着陸・離陸・滑走路の使い方。
 * 表示板のページが切り替わっても航跡と滑走路の推定が途切れないよう、ページの外で持つ。
 */
export class AirportLive {
	readonly airport: Airport;
	/** サーバーが取り直す間隔（秒） */
	readonly intervalS: number;
	data = $state<AircraftResponse | null>(null);
	/** 画面から env-dashboard に届かなかったときの理由 */
	error = $state<string | null>(null);
	/** 取り直した回数。地図を描き直す合図に使う */
	version = $state(0);
	/** 機体ごとの最近の位置。地図に渡すだけなので、リアクティブにしない */
	readonly trails = new Map<string, { t: number; p: [number, number] }[]>();
	/** 機体ごとの、最後に推定した滑走路の使い方。作り直して代入するので raw でよい */
	private runwayUses = $state.raw(new Map<string, { use: RunwayUse; at: number }>());
	/** 一度は問い合わせを終えたか */
	polled = $state(false);
	/** 運用の推定の移り変わり。切り替わったらお知らせに流す */
	flowTrack = $state.raw<FlowTrack>(initialFlowTrack);

	constructor(airport: Airport, intervalS = DEFAULT_INTERVAL_S) {
		this.airport = airport;
		this.intervalS = intervalS;
	}

	/** 範囲内の機体と、空港との関係 */
	rows = $derived.by<Row[]>(() =>
		(this.data?.aircraft ?? [])
			.map((ac) => ({
				...ac,
				phase: phaseOf(ac, this.airport),
				dist: distanceKm([ac.lon, ac.lat], this.airport.center)
			}))
			.filter((r) => r.dist <= COUNT_RADIUS_KM)
	);

	counts = $derived.by(() => {
		const c: Record<Phase, number> = { arriving: 0, departing: 0, ground: 0, other: 0 };
		for (const r of this.rows) c[r.phase]++;
		return c;
	});

	flow = $derived.by(() =>
		estimateFlow(
			[...this.runwayUses.values()].map((v) => v.use),
			this.airport
		)
	);

	/** 着陸に向かう機体（近い順） */
	arriving = $derived.by(() =>
		this.rows.filter((r) => r.phase === 'arriving').sort((a, b) => a.dist - b.dist)
	);

	/** env-dashboard が最近取れているか */
	stale(now: number): boolean {
		const at = this.data?.fetchedAt;
		return this.error !== null || at == null || now - at > staleMs(this.intervalS);
	}

	async poll(): Promise<void> {
		let next: AircraftResponse | null = null;
		try {
			next = await fetchAircraft(this.airport.code);
			this.error = null;
		} catch (e) {
			this.error = e instanceof Error ? e.message : String(e);
		}
		if (next) this.update(next);
		// 値が変わらなくても時間は進むので、運用の推定は毎回見る
		const now = Date.now();
		this.flowTrack = stepFlow(this.flowTrack, this.stale(now) ? null : this.flow.name, now);
		this.polled = true;
	}

	/** env-dashboard から届いた値で、航跡と滑走路の使い方を足す */
	private update(next: AircraftResponse): void {
		// env-dashboard の値が変わっていなければ、航跡も推定も足さない
		if (next.fetchedAt !== null && next.fetchedAt === this.data?.fetchedAt) return;
		const now = Date.now();
		for (const ac of next.aircraft) {
			const list = this.trails.get(ac.hex) ?? [];
			const last = list[list.length - 1];
			if (!last || last.p[0] !== ac.lon || last.p[1] !== ac.lat) {
				list.push({ t: now, p: [ac.lon, ac.lat] });
			}
			this.trails.set(ac.hex, list);
		}
		for (const [hex, list] of this.trails) {
			const kept = list.filter((x) => now - x.t < trailMs(this.intervalS));
			if (kept.length === 0) this.trails.delete(hex);
			else this.trails.set(hex, kept);
		}
		const uses = new Map(this.runwayUses);
		for (const ac of next.aircraft) {
			const use = runwayUseOf(ac, this.airport);
			if (use) uses.set(ac.hex, { use, at: now });
		}
		const windowMs = runwayWindowMs(this.intervalS);
		for (const [hex, v] of uses) if (now - v.at > windowMs) uses.delete(hex);
		this.runwayUses = uses;
		this.data = next;
		this.version += 1;
	}
}
