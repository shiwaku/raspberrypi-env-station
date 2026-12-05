// ADS-B の便名（コールサイン）の先頭 3 文字（ICAO の航空会社コード）から、会社名を引く。
// 羽田・新千歳に来る主な会社だけ。無い会社は名前を出さない
const AIRLINES: Record<string, string> = {
	// 日本
	JAL: '日本航空',
	ANA: '全日空',
	ADO: 'AIRDO',
	SKY: 'スカイマーク',
	SNJ: 'ソラシドエア',
	SFJ: 'スターフライヤー',
	APJ: 'ピーチ',
	JJP: 'ジェットスター',
	SJO: 'スプリング・ジャパン',
	JTA: '日本トランスオーシャン',
	JAC: '日本エアコミューター',
	HAC: '北海道エアシステム',
	FDA: 'フジドリーム',
	IBX: 'IBEX',
	ORC: 'オリエンタルエア',
	AKX: 'ANAウイングス',
	JEX: 'J-AIR',
	NCA: '日本貨物航空',
	TZP: 'ジップエア',
	// 海外
	EVA: 'エバー航空',
	CAL: 'チャイナエアライン',
	TTW: 'タイガーエア台湾',
	SJX: 'スターラックス',
	KAL: '大韓航空',
	AAR: 'アシアナ航空',
	JNA: 'ジンエアー',
	JJA: 'チェジュ航空',
	TWB: 'ティーウェイ航空',
	ABL: 'エアプサン',
	ESR: 'イースター航空',
	CPA: 'キャセイパシフィック',
	HKE: '香港エクスプレス',
	CCA: '中国国際航空',
	CES: '中国東方航空',
	CSN: '中国南方航空',
	SIA: 'シンガポール航空',
	THA: 'タイ国際航空',
	MAS: 'マレーシア航空',
	PAL: 'フィリピン航空',
	HVN: 'ベトナム航空',
	GIA: 'ガルーダ航空',
	QFA: 'カンタス航空',
	UAL: 'ユナイテッド航空',
	DAL: 'デルタ航空',
	AAL: 'アメリカン航空',
	HAL: 'ハワイアン航空',
	ACA: 'エア・カナダ',
	BAW: 'ブリティッシュ・エアウェイズ',
	AFR: 'エールフランス',
	DLH: 'ルフトハンザ',
	FIN: 'フィンエアー',
	UAE: 'エミレーツ航空',
	QTR: 'カタール航空',
	THY: 'ターキッシュエアラインズ'
};

/** 便名（JAL123 など）の会社名。わからなければ null */
export function airlineName(flight: string | null | undefined): string | null {
	const m = flight?.trim().toUpperCase().match(/^([A-Z]{3})\d/);
	return m ? (AIRLINES[m[1]!] ?? null) : null;
}
