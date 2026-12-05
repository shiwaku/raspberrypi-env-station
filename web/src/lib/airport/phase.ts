import type { Phase } from './aircraft.ts';

/** 地図の機体の色。表示板の色に合わせる（着陸は青、離陸は橙） */
export const PHASE_COLOR: Record<Phase, string> = {
	arriving: '#0a78bd',
	departing: '#d47500',
	ground: '#8a979e',
	other: '#1d2b33'
};

/** 表示板の文字の色（Tailwind のクラス） */
export const PHASE_TEXT: Record<Phase, string> = {
	arriving: 'text-arrive',
	departing: 'text-warn',
	ground: 'text-muted',
	other: 'text-fg'
};
