// Global qoidalar — har bir shablonga avtomatik qo'llanadi:
//   required        — majburiy katak bo'sh (null); ball alohida "to'liqlik" savatida
//   non_negative    — manfiy son
//   format (raqam)  — sonli katakka matn / "28/17" kiritilgan (bloklovchi)
//   computed_mismatch — import qilingan qiymat formula natijasidan farq qiladi (ma'lumot)
//   not_empty       — shakl umuman bo'sh: birorta ko'rsatkich kiritilmagan (bloklovchi)
//   min_fill        — ko'rsatkich qatorlarining yarmidan kami to'ldirilgan VA oldingi davrdagidan
//                     ikki barobardan ko'proq kam (ogohlantirish — izoh bilan asoslash mumkin)

import { makeFinding, type RuleEvaluator } from '../context';
import { fillStats } from '../fill';
import { cellKind, cellValueType } from '../model';
import { formatValue, isEmpty, isNumericType, looksComposite } from '../values';

export const required: RuleEvaluator = (rule, ctx) => {
  const { model } = ctx.cur;
  const out = [];
  const reqCols = model.leafColumns.filter((c) => c.required);
  if (!reqCols.length) return [];
  for (const r of model.rows) {
    if (r.isAuto || r.isFormula) continue;
    for (const c of reqCols) {
      if (cellKind(model, r.code, c.path) !== 'input') continue;
      const v = ctx.cur.raw[r.code]?.[c.path];
      if (!isEmpty(v)) continue;
      out.push(
        makeFinding(rule, ctx, {
          where: `${r.code}/${c.path}`,
          cells: [{ row: r.code, col: c.path }],
          actual: null,
          expected: null,
        }),
      );
    }
  }
  return out;
};

export const nonNegative: RuleEvaluator = (rule, ctx) => {
  const out = [];
  for (const [row, cols] of Object.entries(ctx.cur.raw)) {
    for (const [col, v] of Object.entries(cols)) {
      const neg =
        (typeof v === 'number' && v < 0) ||
        (typeof v === 'object' && v !== null && ((v.a ?? 0) < 0 || (v.b ?? 0) < 0));
      if (!neg) continue;
      if (!ctx.cur.model.rowByCode.has(row) || !ctx.cur.model.columnByPath.has(col)) continue;
      out.push(makeFinding(rule, ctx, { where: `${row}/${col}`, cells: [{ row, col }], actual: v, expected: 0 }));
    }
  }
  return out;
};

export const numericFormat: RuleEvaluator = (rule, ctx) => {
  const { model } = ctx.cur;
  const out = [];
  for (const [row, cols] of Object.entries(ctx.cur.raw)) {
    for (const [col, v] of Object.entries(cols)) {
      if (typeof v !== 'string' || v === 'NA' || isEmpty(v)) continue;
      if (!model.rowByCode.has(row) || !model.columnByPath.has(col)) continue;
      const t = cellValueType(model, row, col);
      if (!isNumericType(t) || t === 'pair') continue;
      if (cellKind(model, row, col) === 'disabled') continue;
      const composite = looksComposite(v);
      out.push(
        makeFinding(rule, ctx, {
          where: `${row}/${col}`,
          cells: [{ row, col }],
          actual: v,
          expected: null,
          message: composite
            ? `Bitta katakka "${v}" ko'rinishida ikki qiymat yozilgan — gazeta va jurnalni (ikki ko'rsatkichni) alohida kiriting`
            : `Sonli katakka matn kiritilgan: "${v}"`,
        }),
      );
    }
  }
  return out;
};

export const computedMismatch: RuleEvaluator = (rule, ctx) =>
  ctx.cur.grid.mismatches.map((m) =>
    makeFinding(rule, ctx, {
      where: `${m.row}/${m.col}`,
      cells: [{ row: m.row, col: m.col }],
      actual: m.computed,
      expected: m.stored,
      message: `${rule.message}: hisoblangan ${formatValue(m.computed)}, kiritilgan ${formatValue(m.stored)}`,
    }),
  );

export const notEmpty: RuleEvaluator = (rule, ctx) => {
  const s = fillStats(ctx.cur.model, ctx.cur.raw);
  if (!s.cells || s.filledCells > 0) return [];
  return [
    makeFinding(rule, ctx, {
      where: '*',
      cells: s.firstCell ? [s.firstCell] : [],
      actual: 0,
      expected: 1,
      message: rule.message,
    }),
  ];
};

/** Qatorlarning shu ulushidan kami to'ldirilsa — ogohlantirish (agar oldingi davrda ham shunday bo'lmagan bo'lsa) */
export const MIN_FILL_SHARE = 0.5;
/** Oldingi davrga nisbatan shuncha martadan ko'p kamaygan bo'lsa — "ancha kam" */
export const MIN_FILL_VS_PREV = 0.5;

export const minFill: RuleEvaluator = (rule, ctx) => {
  const s = fillStats(ctx.cur.model, ctx.cur.raw);
  // bo'sh shakl — not_empty qoidasi (bloklovchi) ushlaydi
  if (!s.rows || s.filledCells === 0) return [];
  const need = Math.ceil(s.rows * MIN_FILL_SHARE);
  if (s.filledRows >= need) return [];
  // shakl tabiatan siyrak bo'lishi mumkin (masalan, faqat Telegram kanali bor tashkilot):
  // oldingi davrda ham shuncha to'ldirilgan bo'lsa — ogohlantirilmaydi
  // oldingi davr bo'lmasa (birinchi hisobot) — solishtirish asosi yo'q, faqat bo'sh shakl bloklanadi
  const prev = ctx.prev ? fillStats(ctx.prev.model, ctx.prev.raw) : null;
  if (!prev || prev.filledRows === 0 || s.filledRows >= Math.ceil(prev.filledRows * MIN_FILL_VS_PREV)) return [];
  const pct = Math.round((s.filledRows / s.rows) * 100);
  const tail = ` (oldingi davrda ${prev.filledRows} ta)`;
  return [
    makeFinding(rule, ctx, {
      where: '*',
      cells: [],
      actual: s.filledRows,
      expected: need,
      message: `Shakl kam to'ldirilgan: ${s.rows} ta ko'rsatkich qatoridan ${s.filledRows} tasi kiritilgan (${pct}%)${tail}. Kamida ${need} tasini to'ldiring yoki izoh bilan asoslang`,
    }),
  ];
};
