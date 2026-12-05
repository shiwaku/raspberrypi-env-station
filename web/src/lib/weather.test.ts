import { describe, expect, it } from 'vitest';
import type { OfficeWeather } from './api.ts';
import { shortPeriod, warningText, weatherNotices } from './weather.ts';

type Warning = NonNullable<OfficeWeather['warnings']>[number];

function office(warnings: Warning[] | null): OfficeWeather {
	return { weather: null, pop: null, high: null, low: null, warnings, warning_time: null };
}

describe('shortPeriod（時間帯の短い名前）', () => {
	it('全角の「１２時から１８時まで」を「12〜18時」にする', () => {
		expect(shortPeriod('１２時から１８時まで')).toBe('12〜18時');
		expect(shortPeriod('０６時から１２時まで')).toBe('6〜12時');
	});

	it('半角でも同じ', () => {
		expect(shortPeriod('18時から24時まで')).toBe('18〜24時');
	});

	it('それ以外の名前はそのまま', () => {
		expect(shortPeriod('今日日中')).toBe('今日日中');
	});
});

describe('warningText（警報・注意報の表示）', () => {
	it('データがなければ「—」', () => {
		expect(warningText(null)).toEqual({ text: '—', tone: 'dim' });
		expect(warningText(office(null))).toEqual({ text: '—', tone: 'dim' });
	});

	it('何も出ていなければ「発表なし」で緑', () => {
		expect(warningText(office([]))).toEqual({ text: '発表なし', tone: 'green' });
	});

	it('注意報だけなら橙', () => {
		const w = office([{ name: '乾燥注意報', status: '発表', level: 'advisory' }]);
		expect(warningText(w)).toEqual({ text: '乾燥注意報', tone: 'amber' });
	});

	it('警報があれば赤で、重いものから並べる', () => {
		const w = office([
			{ name: '雷注意報', status: '継続', level: 'advisory' },
			{ name: '大雨警報', status: '発表', level: 'warning' },
			{ name: '大雪特別警報', status: '発表', level: 'emergency' }
		]);
		expect(warningText(w)).toEqual({ text: '大雪特別警報・大雨警報・雷注意報', tone: 'red' });
	});
});

describe('weatherNotices（お知らせに流す警報）', () => {
	it('警報と特別警報だけを出し、注意報は出さない', () => {
		const notices = weatherNotices({
			札幌: office([
				{ name: '大雪警報', status: '発表', level: 'warning' },
				{ name: '雷注意報', status: '発表', level: 'advisory' }
			]),
			東京: office([{ name: '乾燥注意報', status: '継続', level: 'advisory' }]),
			大阪: null
		});
		expect(notices).toEqual([{ text: '札幌　大雪警報が発表されています', tone: 'red' }]);
	});

	it('何もなければ空', () => {
		expect(weatherNotices({ 東京: office(null) })).toEqual([]);
	});
});
