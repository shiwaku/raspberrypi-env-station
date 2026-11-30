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

/** 数える範囲（km）。地図にも同じ半径の円を描く */
export const COUNT_RADIUS_KM = 50;
/** 滑走路の使われ方を覚えておく時間（ms） */
const RUNWAY_WINDOW_MS = 15 * 60_000;
/** 航跡を残す時間（ms） */
const TRAIL_MS = 10 * 60_000;
/** env-dashboard がこれより長く取れていなければ「受信なし」にする（ms） */
const STALE_MS = 3 * 60_000;

export type Row = Aircraft & { phase: Phase; dist: number };

/**
 * 1 空港分の機体と、そこから推定する着陸・離陸・滑走路の使い方。
 * 表示板のページが切り替わっても航跡と滑走路の推定が途切れないよう、ページの外で持つ。
 */
export class AirportLive {
	readonly airport: Airport;
	data = $state<AircraftResponse | null>(null);
	/** 画面から env-dashboard に届かなかったときの理由 */
	error = $state<string | null>(null);
	/** 取り直した回数。地図を描き直す合図に使う */
	version = $state(0);
	/** 機体ごとの最近の位置。地図に渡すだけなので、リアクティブにしない */
	readonly trails = new Map<string, { t: number; p: [number, number] }[]>();
	/** 機体ごとの、最後に推定した滑走路の使い方。作り直して代入するので raw でよい */
	private runwayUses = $state.raw(new Map<string, { use: RunwayUse; at: number }>());

	constructor(airport: Airport) {
		this.airport = airport;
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
		return this.error !== null || at == null || now - at > STALE_MS;
	}

	async poll(): Promise<void> {
		let next: AircraftResponse;
		try {
			next = await fetchAircraft(this.airport.code);
			this.error = null;
		} catch (e) {
			this.error = e instanceof Error ? e.message : String(e);
			return;
		}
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
			const kept = list.filter((x) => now - x.t < TRAIL_MS);
			if (kept.length === 0) this.trails.delete(hex);
			else this.trails.set(hex, kept);
		}
		const uses = new Map(this.runwayUses);
		for (const ac of next.aircraft) {
			const use = runwayUseOf(ac, this.airport);
			if (use) uses.set(ac.hex, { use, at: now });
		}
		for (const [hex, v] of uses) if (now - v.at > RUNWAY_WINDOW_MS) uses.delete(hex);
		this.runwayUses = uses;
		this.data = next;
		this.version += 1;
	}
}
