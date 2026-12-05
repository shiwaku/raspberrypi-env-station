import type { Notice } from '../notices.ts';

/** 同じ運用の推定がこれだけ続いたら、切り替わったとみなす（ms） */
export const FLOW_HOLD_MS = 10 * 60_000;
/** 運用が切り替わったお知らせを出しておく時間（ms） */
export const FLOW_SHOW_MS = 30 * 60_000;

/**
 * 運用の推定の移り変わり。低空の機体が少ないと推定がふらつくので、
 * 同じ推定がしばらく続いてから切り替わったとみなす
 */
export interface FlowTrack {
	/** 切り替わったとみなした運用。まだ決まっていなければ null */
	settled: string | null;
	/** いま続いている推定と、続きはじめた時刻 */
	candidate: string | null;
	since: number;
	/** 切り替わったお知らせ。until を過ぎたら出さない */
	change: { name: string; until: number } | null;
}

export const initialFlowTrack: FlowTrack = {
	settled: null,
	candidate: null,
	since: 0,
	change: null
};

/**
 * 新しい推定 name（決められない・受信なしなら null）を足して、次の状態を返す。
 * 画面を開いて最初に決まった運用はお知らせにしない（開くたびに流れないように）
 */
export function stepFlow(track: FlowTrack, name: string | null, now: number): FlowTrack {
	let { settled, candidate, since, change } = track;
	if (name !== candidate) {
		candidate = name;
		since = now;
	}
	if (candidate !== null && candidate !== settled && now - since >= FLOW_HOLD_MS) {
		if (settled !== null) change = { name: candidate, until: now + FLOW_SHOW_MS };
		settled = candidate;
	}
	if (change && now > change.until) change = null;
	return { settled, candidate, since, change };
}

/** 空港ごとの、お知らせに使う値 */
export interface AirportStatus {
	/** 空港の名前（羽田など） */
	name: string;
	/** 一度は問い合わせを終えたか。開いた直後に「取得できません」を出さないため */
	polled: boolean;
	/** env-dashboard から新しい値が届いていないか */
	stale: boolean;
	flow: FlowTrack;
}

/** 空港の機体が取れない・運用が切り替わったときのお知らせ */
export function airportNotices(list: AirportStatus[], now: number): Notice[] {
	const out: Notice[] = [];
	for (const a of list) {
		if (a.polled && a.stale) {
			out.push({ text: `${a.name}の機体を取得できません`, tone: 'amber' });
			continue;
		}
		const c = a.flow.change;
		if (c && now <= c.until) {
			out.push({ text: `${a.name}の滑走路の使い方が「${c.name}」に変わりました`, tone: 'white' });
		}
	}
	return out;
}
