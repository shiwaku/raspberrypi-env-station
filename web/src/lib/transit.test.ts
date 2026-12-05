import { describe, expect, it } from 'vitest';
import type { Flight, Train } from './api.ts';
import { dataTime, flightRow, trainRow, transitNotices, upcoming } from './transit.ts';

/** 定刻どおりの便に、試したい値だけを上書きする */
function flight(over: Partial<Flight>): Flight {
	return {
		number: 'JL500',
		airline: 'JAL',
		from: 'CTS',
		to: 'HND',
		scheduled: '10:00',
		estimated: null,
		actual: null,
		gate: '5',
		status: null,
		status_ja: null,
		summary: null,
		text: null,
		date: null,
		...over
	};
}

function train(over: Partial<Train>): Train {
	return {
		railway: 'odpt.Railway:TokyoMetro.Marunouchi',
		name: '丸ノ内線',
		operator: '東京メトロ',
		status: null,
		text: null,
		cause: null,
		date: null,
		...over
	};
}

describe('flightRow（飛行機の 1 行）', () => {
	it('何もなければ定刻で緑', () => {
		expect(flightRow(flight({}))).toEqual({
			number: 'JL500',
			scheduled: '10:00',
			changed: null,
			gate: '5',
			status: '定刻',
			tone: 'green'
		});
	});

	it('欠航は赤で、時刻が変わっていても欠航を出す', () => {
		const row = flightRow(flight({ status: 'Cancelled', estimated: '11:00' }));
		expect(row).toMatchObject({ status: '欠航', tone: 'red' });
	});

	it('変更時刻が定刻と違えば遅延で橙', () => {
		expect(flightRow(flight({ estimated: '10:30' }))).toMatchObject({
			changed: '10:30',
			status: '遅延',
			tone: 'amber'
		});
	});

	it('変更時刻が定刻と同じなら変更なし', () => {
		expect(flightRow(flight({ estimated: '10:00' }))).toMatchObject({ changed: null, status: '定刻' });
	});

	it('概要（出発遅れ など）があればそれを橙で出す', () => {
		expect(flightRow(flight({ summary: '出発遅れ' }))).toMatchObject({ status: '出発遅れ', tone: 'amber' });
	});

	it('搭乗中などの手続きは日本語の状況を緑で出す', () => {
		const row = flightRow(flight({ status: 'Boarding', status_ja: '搭乗中' }));
		expect(row).toMatchObject({ status: '搭乗中', tone: 'green' });
	});

	it('それ以外の状況は橙で、日本語がなければ英語のまま', () => {
		expect(flightRow(flight({ status: 'Delayed' }))).toMatchObject({ status: 'Delayed', tone: 'amber' });
	});

	it('出発予定（EstimatedDeparture）は定刻とみなす', () => {
		expect(flightRow(flight({ status: 'EstimatedDeparture' }))).toMatchObject({ status: '定刻', tone: 'green' });
	});

	it('時刻やゲートがなければ「—」', () => {
		expect(flightRow(flight({ scheduled: null, gate: null }))).toMatchObject({ scheduled: '—', gate: '—' });
	});
});

describe('upcoming（これから出る便）', () => {
	const flights = [
		flight({ number: 'A', scheduled: '12:00' }),
		flight({ number: 'B', scheduled: '09:00', status: 'Departed' }),
		flight({ number: 'C', scheduled: '11:00' }),
		flight({ number: 'D', scheduled: '08:00', from: 'HND', to: 'CTS' }),
		flight({ number: 'E', scheduled: '10:00', status: 'Cancelled' }),
		flight({ number: 'F', scheduled: '13:00' })
	];

	it('その路線のまだ出ていない便を、定刻の早い順に出す', () => {
		expect(upcoming(flights, 'CTS', 'HND', 10).map((f) => f.number)).toEqual(['E', 'C', 'A', 'F']);
	});

	it('count 便までにする', () => {
		expect(upcoming(flights, 'CTS', 'HND', 2).map((f) => f.number)).toEqual(['E', 'C']);
	});
});

describe('trainRow（地下鉄の 1 行）', () => {
	it('状況がなければ平常で緑', () => {
		expect(trainRow(train({}))).toEqual({ name: '丸ノ内線', status: '平常', tone: 'green' });
	});

	it('見合わせ・運休・運転中止は赤', () => {
		expect(trainRow(train({ status: '運転見合わせ' })).tone).toBe('red');
		expect(trainRow(train({ status: '一部運休' })).tone).toBe('red');
		expect(trainRow(train({ status: '運転中止' })).tone).toBe('red');
	});

	it('遅延などは橙', () => {
		expect(trainRow(train({ status: '遅延' }))).toEqual({ name: '丸ノ内線', status: '遅延', tone: 'amber' });
	});
});

describe('transitNotices（お知らせに流す運行情報）', () => {
	const airports = { CTS: '新千歳', HND: '羽田' };
	const routes: [string, string][] = [['CTS', 'HND']];

	it('欠航と地下鉄の乱れを出し、平常の路線は出さない', () => {
		const notices = transitNotices(
			[flight({ status: 'Cancelled' }), flight({ number: 'JL502', scheduled: '11:00' })],
			[train({ status: '運転見合わせ', text: '信号故障のため' }), train({ name: '銀座線', status: '遅延', text: null }), train({ name: '東西線' })],
			airports,
			routes
		);
		expect(notices).toEqual([
			{ text: 'JL500 新千歳10:00発 羽田行き 欠航', tone: 'red' },
			{ text: '丸ノ内線 運転見合わせ：信号故障のため', tone: 'red' },
			{ text: '銀座線 遅延：', tone: 'amber' }
		]);
	});

	it('空港の名前がなければコードのまま出し、表示する路線でない便は出さない', () => {
		const notices = transitNotices(
			[flight({ from: 'OKA', to: 'HND', status: 'Cancelled' }), flight({ status: 'Cancelled', to: 'NRT' })],
			[],
			airports,
			[['OKA', 'HND']]
		);
		expect(notices).toEqual([{ text: 'JL500 OKA10:00発 羽田行き 欠航', tone: 'red' }]);
	});

	it('何もなければ空', () => {
		expect(transitNotices([flight({})], [train({})], airports, routes)).toEqual([]);
	});
});

describe('dataTime（データの時刻）', () => {
	it('一番新しい時刻を返す', () => {
		expect(
			dataTime(
				[flight({ date: '2026-12-05T09:00:00+09:00' }), flight({ date: null })],
				[train({ date: '2026-12-05T09:05:00+09:00' })]
			)
		).toBe('2026-12-05T09:05:00+09:00');
	});

	it('時刻が一つもなければ null', () => {
		expect(dataTime([flight({})], [])).toBeNull();
	});
});
