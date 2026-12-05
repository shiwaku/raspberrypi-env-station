import { describe, expect, it } from 'vitest';
import {
	distanceKm,
	estimateFlow,
	normalize,
	phaseOf,
	runwayNumber,
	runwayUseOf,
	type Aircraft,
	type RunwayUse
} from './aircraft.ts';
import { buildRunway, type Airport } from './airports.ts';

// 試し用の空港。南北に平行な滑走路が 2 本（西が 36L/18R、東が 36R/18L）。
// 進入端は南が北緯 35.00 度、北が 35.03 度（長さ約 3.3km）。東西の間は約 0.9km
const airport: Airport = {
	code: 'HND',
	name: '試しの空港',
	center: [140.005, 35.015],
	zoom: 12,
	runways: [
		buildRunway('18R/36L', [
			[140.0, 35.0],
			[140.0, 35.03]
		]),
		buildRunway('18L/36R', [
			[140.01, 35.0],
			[140.01, 35.03]
		])
	],
	flowNames: { '36': '北風の運用' }
};

/** 決まった値の機体に、試したい値だけを上書きする */
function ac(over: Partial<Aircraft>): Aircraft {
	return {
		hex: 'abc123',
		flight: 'JAL123',
		reg: null,
		type: null,
		lon: 140.0,
		lat: 34.95,
		alt: 5000,
		onGround: false,
		gs: 200,
		track: 0,
		vrate: 0,
		squawk: null,
		seenPos: 0,
		...over
	};
}

describe('normalize', () => {
	it('位置か hex がなければ null', () => {
		expect(normalize({ hex: 'a', lat: 35 })).toBeNull();
		expect(normalize({ hex: 'a', lon: 140 })).toBeNull();
		expect(normalize({ lon: 140, lat: 35 })).toBeNull();
		expect(normalize({ hex: '  ', lon: 140, lat: 35 })).toBeNull();
	});

	it('地上の機体は高度を null にする', () => {
		const a = normalize({ hex: 'a', lon: 140, lat: 35, alt_baro: 'ground' });
		expect(a?.onGround).toBe(true);
		expect(a?.alt).toBeNull();
	});

	it('便名の空白を取り、向きと昇降率は代わりの値も使う', () => {
		const a = normalize({
			hex: 'a',
			lon: 140,
			lat: 35,
			flight: 'ANA12  ',
			alt_baro: 3000,
			true_heading: 90,
			geom_rate: -640
		});
		expect(a).toMatchObject({ flight: 'ANA12', alt: 3000, onGround: false, track: 90, vrate: -640 });
	});

	it('数でない値や NaN は null にする', () => {
		const a = normalize({ hex: 'a', lon: 140, lat: 35, gs: 'fast', track: Number.NaN });
		expect(a?.gs).toBeNull();
		expect(a?.track).toBeNull();
	});
});

describe('distanceKm', () => {
	it('緯度 1 度はおよそ 111km', () => {
		expect(distanceKm([140, 35], [140, 36])).toBeCloseTo(111.2, 0);
	});

	it('同じ点ならほぼ 0（計算の誤差で 1m 未満のずれは出る）', () => {
		expect(distanceKm([140, 35], [140, 35])).toBeLessThan(0.001);
	});
});

describe('phaseOf（着陸・離陸の分け方）', () => {
	it('地上にいれば「地上」', () => {
		expect(phaseOf(ac({ onGround: true, alt: null }), airport)).toBe('ground');
	});

	it('高度がわからなければ「そのほか」', () => {
		expect(phaseOf(ac({ alt: null }), airport)).toBe('other');
	});

	it('空港に向かって降りていれば「着陸に向かう」', () => {
		expect(phaseOf(ac({ alt: 5000, vrate: -800, track: 0 }), airport)).toBe('arriving');
	});

	it('空港から離れる向きに降りていれば「そのほか」', () => {
		expect(phaseOf(ac({ alt: 5000, vrate: -800, track: 180 }), airport)).toBe('other');
	});

	it('とても低く降りていれば、向きによらず「着陸に向かう」', () => {
		expect(phaseOf(ac({ alt: 2000, vrate: -800, track: 180 }), airport)).toBe('arriving');
	});

	it('高すぎる降下は着陸とみなさない', () => {
		expect(phaseOf(ac({ alt: 20000, vrate: -2000, track: 0 }), airport)).toBe('other');
	});

	it('空港から離れる向きに上っていれば「離陸して上昇中」', () => {
		expect(phaseOf(ac({ alt: 5000, vrate: 1500, track: 180 }), airport)).toBe('departing');
	});

	it('空港に向かって上っていれば、通過とみて「そのほか」', () => {
		expect(phaseOf(ac({ alt: 8000, vrate: 1500, track: 0 }), airport)).toBe('other');
	});

	it('とても低く上っていれば、向きによらず「離陸して上昇中」', () => {
		expect(phaseOf(ac({ alt: 1500, vrate: 1500, track: 0 }), airport)).toBe('departing');
	});

	it('昇降率が小さくても、低くて近くで空港に向かっていれば「着陸に向かう」', () => {
		expect(phaseOf(ac({ alt: 2000, vrate: 0, track: 0 }), airport)).toBe('arriving');
		expect(phaseOf(ac({ alt: 2000, vrate: null, track: 0 }), airport)).toBe('arriving');
	});

	it('低くて空港に向かっていても、遠ければ「そのほか」', () => {
		// 約 30km 南
		expect(phaseOf(ac({ lat: 34.75, alt: 2000, vrate: 0, track: 0 }), airport)).toBe('other');
	});

	it('水平に飛んでいて高ければ「そのほか」', () => {
		expect(phaseOf(ac({ alt: 10000, vrate: 0, track: 0 }), airport)).toBe('other');
	});
});

describe('runwayUseOf（どの滑走路を使っているか）', () => {
	// 西の滑走路の南の端から約 2km 手前、北向きで低く飛ぶ機体
	const short = { lon: 140.0, lat: 34.982, alt: 800, gs: 140, track: 2 };

	it('滑走路の手前を降りていれば、その向きで着陸', () => {
		expect(runwayUseOf(ac({ ...short, vrate: -700 }), airport)).toEqual({
			hex: 'abc123',
			flight: 'JAL123',
			designator: '36L',
			kind: 'arrival'
		});
	});

	it('昇降率がなければ、進入端より手前なら着陸', () => {
		expect(runwayUseOf(ac({ ...short, vrate: null }), airport)?.kind).toBe('arrival');
	});

	it('昇降率がなければ、進入端より先なら離陸', () => {
		const use = runwayUseOf(ac({ ...short, lat: 35.04, vrate: null }), airport);
		expect(use).toMatchObject({ designator: '36L', kind: 'departure' });
	});

	it('昇降率が大きければ、位置より昇降率で決める', () => {
		// 進入端より手前でも上っていれば離陸
		expect(runwayUseOf(ac({ ...short, vrate: 1200 }), airport)?.kind).toBe('departure');
	});

	it('南向きなら反対側の番号（18R）になる', () => {
		const use = runwayUseOf(ac({ lon: 140.0, lat: 35.05, alt: 800, gs: 140, track: 180, vrate: -700 }), airport);
		expect(use).toMatchObject({ designator: '18R', kind: 'arrival' });
	});

	it('平行な滑走路は、中心線に近い方を選ぶ', () => {
		const use = runwayUseOf(ac({ ...short, lon: 140.008, vrate: -700 }), airport);
		expect(use?.designator).toBe('36R');
	});

	it('地上・高い・遅い・向きが違う・横にずれている・遠い機体は対象外', () => {
		const base = { ...short, vrate: -700 };
		expect(runwayUseOf(ac({ ...base, onGround: true }), airport)).toBeNull();
		expect(runwayUseOf(ac({ ...base, track: null }), airport)).toBeNull();
		expect(runwayUseOf(ac({ ...base, alt: 5000 }), airport)).toBeNull();
		expect(runwayUseOf(ac({ ...base, gs: 60 }), airport)).toBeNull();
		expect(runwayUseOf(ac({ ...base, track: 90 }), airport)).toBeNull();
		// 西へ約 2.7km ずれている
		expect(runwayUseOf(ac({ ...base, lon: 139.97 }), airport)).toBeNull();
		// 約 20km 南
		expect(runwayUseOf(ac({ ...base, lat: 34.83 }), airport)).toBeNull();
	});
});

describe('runwayNumber', () => {
	it('L・R・C を取る', () => {
		expect(runwayNumber('34L')).toBe('34');
		expect(runwayNumber('16R')).toBe('16');
		expect(runwayNumber('01C')).toBe('01');
		expect(runwayNumber('05')).toBe('05');
	});
});

describe('estimateFlow（運用の推定）', () => {
	const use = (designator: string, kind: RunwayUse['kind']): RunwayUse => ({
		hex: designator + kind,
		flight: null,
		designator,
		kind
	});

	it('着陸の多い順に並べ、運用の名前を着陸の滑走路から引く', () => {
		const flow = estimateFlow(
			[use('36R', 'arrival'), use('36L', 'arrival'), use('36L', 'arrival'), use('36R', 'departure')],
			airport
		);
		expect(flow.name).toBe('北風の運用');
		expect(flow.arrivals).toEqual([
			{ designator: '36L', count: 2 },
			{ designator: '36R', count: 1 }
		]);
		expect(flow.departures).toEqual([{ designator: '36R', count: 1 }]);
	});

	it('同じ数なら番号の順', () => {
		const flow = estimateFlow([use('36R', 'arrival'), use('36L', 'arrival')], airport);
		expect(flow.arrivals.map((x) => x.designator)).toEqual(['36L', '36R']);
	});

	it('名前が決まっていない番号なら「○○ に着陸」', () => {
		expect(estimateFlow([use('18R', 'arrival')], airport).name).toBe('18 に着陸');
	});

	it('着陸がなければ離陸から決める', () => {
		expect(estimateFlow([use('18L', 'departure')], airport).name).toBe('18 から離陸');
	});

	it('何もなければ名前は null', () => {
		expect(estimateFlow([], airport)).toEqual({ name: null, arrivals: [], departures: [] });
	});
});
