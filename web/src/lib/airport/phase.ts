import type { Phase } from './aircraft.ts';

/** 地図の機体の色。表示板の LED の色に合わせる（着陸は水色、離陸は橙） */
export const PHASE_COLOR: Record<Phase, string> = {
	arriving: '#3fc8ff',
	departing: '#ffa21a',
	ground: '#8a8a84',
	other: '#eeeeea'
};

/** 表示板の文字の色（Tailwind のクラス） */
export const PHASE_TEXT: Record<Phase, string> = {
	arriving: 'text-led-cyan',
	departing: 'text-led-amber',
	ground: 'text-led-dim',
	other: 'text-led-white'
};
