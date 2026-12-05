import { describe, expect, it } from 'vitest';
import { co2Level, HUMIDITY_RANGE, inRange, TEMP_RANGE } from './co2.ts';

describe('co2Level（CO2 の判定）', () => {
	it('800ppm 未満は良好', () => {
		expect(co2Level(400)).toBe('good');
		expect(co2Level(799)).toBe('good');
	});

	it('800ppm から 1,000ppm 未満はやや高め', () => {
		expect(co2Level(800)).toBe('warn');
		expect(co2Level(999)).toBe('warn');
	});

	it('1,000ppm からは要換気', () => {
		expect(co2Level(1000)).toBe('bad');
		expect(co2Level(2500)).toBe('bad');
	});
});

describe('inRange（基準の範囲内か）', () => {
	it('両端を含む', () => {
		expect(inRange(18, TEMP_RANGE)).toBe(true);
		expect(inRange(28, TEMP_RANGE)).toBe(true);
		expect(inRange(40, HUMIDITY_RANGE)).toBe(true);
		expect(inRange(70, HUMIDITY_RANGE)).toBe(true);
	});

	it('外れていれば false', () => {
		expect(inRange(17.9, TEMP_RANGE)).toBe(false);
		expect(inRange(28.1, TEMP_RANGE)).toBe(false);
		expect(inRange(39, HUMIDITY_RANGE)).toBe(false);
		expect(inRange(71, HUMIDITY_RANGE)).toBe(false);
	});
});
