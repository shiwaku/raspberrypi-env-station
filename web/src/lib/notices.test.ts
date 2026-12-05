import { describe, expect, it } from 'vitest';
import type { Latest } from './api.ts';
import { buildNotices } from './notices.ts';

/** 基準内の計測値に、試したい値だけを上書きする */
function latest(over: Partial<Latest>): Latest {
	return { ts: '2026-12-05T09:00:00+09:00', co2_ppm: 600, temperature_c: 22, humidity_pct: 50, ...over };
}

describe('buildNotices（計測値からのお知らせ）', () => {
	it('すべて基準内なら何も出さない', () => {
		expect(buildNotices(latest({}), false, null)).toEqual([]);
	});

	it('計測値がなければ何も出さない', () => {
		expect(buildNotices(null, false, null)).toEqual([]);
		expect(buildNotices(latest({ co2_ppm: null, temperature_c: null, humidity_pct: null }), false, null)).toEqual([]);
	});

	it('CO2 が 1,000ppm 以上なら換気を赤で出す', () => {
		expect(buildNotices(latest({ co2_ppm: 1234.4 }), false, null)).toEqual([
			{
				text: 'CO₂ が基準の 1,000ppm を超えています（1,234ppm）。窓を開けて換気してください',
				tone: 'red'
			}
		]);
	});

	it('CO2 がやや高めなら橙で出す', () => {
		expect(buildNotices(latest({ co2_ppm: 850 }), false, null)).toEqual([
			{ text: 'CO₂ が 850ppm とやや高めです。早めに換気してください', tone: 'amber' }
		]);
	});

	it('室温と湿度が基準の外なら橙で出す', () => {
		expect(buildNotices(latest({ temperature_c: 30, humidity_pct: 30 }), false, null)).toEqual([
			{ text: '室温が基準（18〜28℃）の外です', tone: 'amber' },
			{ text: '湿度が基準（40〜70%）の外です', tone: 'amber' }
		]);
	});

	it('値が古いときは、古い値での注意は出さずに「届いていない」だけ出す', () => {
		expect(buildNotices(latest({ co2_ppm: 1500, temperature_c: 35 }), true, null)).toEqual([
			{ text: '室内環境の計測値が 5 分以上届いていません', tone: 'amber' }
		]);
	});

	it('サーバーにつながらなければ、それを最初に赤で出す', () => {
		expect(buildNotices(null, true, 'fetch failed')).toEqual([
			{ text: 'ダッシュボードのサーバーに接続できません', tone: 'red' },
			{ text: '室内環境の計測値が 5 分以上届いていません', tone: 'amber' }
		]);
	});
});
