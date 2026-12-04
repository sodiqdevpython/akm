// conditional_required, pair_compare, value_type, format

import { makeFinding, val, type RuleEvaluator } from '../context';
import { evalExpr, isTruthy, resolveColumnIdent } from '../expr';
import { cellKind, cellValueType, matchColumns, matchRows } from '../model';
import { isEmpty, isNumericType, isPair, looksComposite, num } from '../values';

/**
 * Shart bajarilsa maydon majburiy. "then" — "link" yoki "a|b" (biri yetarli).
 * Qo'llanish sohasi — barg qatorlar: guruh qatorining mazmuni uning bolalarida yoziladi.
 */
export const conditionalRequired: RuleEvaluator = (rule, ctx) => {
  const { model } = ctx.cur;
  if (!rule.if || !rule.then) return [];
  const targets = rule.then.split('|').map((s) => s.trim());
  const exists = (p: string) => model.columnByPath.has(p);
  const out = [];
  for (const r of matchRows(model, rule.rows, { leafOnly: true })) {
    const live = targets.filter((t) => cellKind(model, r.code, t) !== 'disabled');
    if (!live.length) continue;
    const cond = evalExpr(rule.if, (id) => {
      const p = resolveColumnIdent(id, '', exists);
      return p ? val(ctx.cur, r.code, p) : null;
    });
    if (!isTruthy(cond)) continue;
    const filled = live.some((t) => {
      if (!isEmpty(val(ctx.cur, r.code, t))) return true;
      if (model.columnByPath.get(t)?.valueType === 'file') {
        return (ctx.cur.attachments ?? []).some((a) => a.rowCode === r.code);
      }
      return false;
    });
    if (filled) continue;
    out.push(
      makeFinding(rule, ctx, {
        where: `${r.code}/${live[0]}`,
        cells: live.map((t) => ({ row: r.code, col: t })),
        actual: null,
        expected: null,
      }),
    );
  }
  return out;
};

/** Juftlikda a ≤ b (masalan J3 "7/64": qo'llanma ≤ adabiyot) */
export const pairCompare: RuleEvaluator = (rule, ctx) => {
  const { model } = ctx.cur;
  const out = [];
  for (const r of matchRows(model, rule.rows)) {
    for (const c of matchColumns(model, rule.columns)) {
      const v = val(ctx.cur, r.code, c.path);
      if (!isPair(v) || v.a === null || v.b === null) continue;
      const ok = rule.op === 'a>=b' ? v.a >= v.b : v.a <= v.b;
      if (ok) continue;
      out.push(
        makeFinding(rule, ctx, {
          where: `${r.code}/${c.path}`,
          cells: [{ row: r.code, col: c.path }],
          actual: v.a,
          expected: v.b,
        }),
      );
    }
  }
  return out;
};

/** Butun son / manfiy emas */
export const valueType: RuleEvaluator = (rule, ctx) => {
  const { model } = ctx.cur;
  const out = [];
  const cols = matchColumns(model, rule.columns);
  for (const r of matchRows(model, rule.rows)) {
    for (const c of cols) {
      if (cellKind(model, r.code, c.path) === 'disabled') continue;
      const v = val(ctx.cur, r.code, c.path);
      const nums = isPair(v) ? [v.a, v.b] : [num(v)];
      const bad = nums.some((n) => n !== null && rule.integer && !Number.isInteger(n));
      if (!bad) continue;
      out.push(
        makeFinding(rule, ctx, {
          where: `${r.code}/${c.path}`,
          cells: [{ row: r.code, col: c.path }],
          actual: v,
          expected: null,
        }),
      );
    }
  }
  return out;
};

const URL_RE = /^https?:\/\/[^\s/$.?#][^\s]*\.[^\s]+$/i;

/** URL formati; "28/17" kabi ikki qiymatni bitta katakka yozishni taqiqlash */
export const format: RuleEvaluator = (rule, ctx) => {
  const { model } = ctx.cur;
  const out = [];
  const cols = matchColumns(model, rule.columns);
  for (const r of matchRows(model, rule.rows)) {
    for (const c of cols) {
      if (cellKind(model, r.code, c.path) === 'disabled') continue;
      const raw = ctx.cur.raw[r.code]?.[c.path];
      if (typeof raw !== 'string' || raw === 'NA' || isEmpty(raw)) continue;
      if (rule.format === 'url') {
        if (URL_RE.test(raw.trim())) continue;
        const fixed = `https://${raw.trim().replace(/^\/+/, '')}`;
        out.push(
          makeFinding(rule, ctx, {
            where: `${r.code}/${c.path}`,
            cells: [{ row: r.code, col: c.path }],
            actual: raw,
            expected: null,
            autoFix: URL_RE.test(fixed)
              ? { label: "https:// qo'shish", patches: [{ row: r.code, col: c.path, value: fixed.replace(/^https:\/\/([A-Z])/, (_, ch) => `https://${ch.toLowerCase()}`) }] }
              : undefined,
          }),
        );
      } else if (rule.format === 'no_composite') {
        if (!isNumericType(cellValueType(model, r.code, c.path)) || cellValueType(model, r.code, c.path) === 'pair') continue;
        if (!looksComposite(raw)) continue;
        out.push(
          makeFinding(rule, ctx, {
            where: `${r.code}/${c.path}`,
            cells: [{ row: r.code, col: c.path }],
            actual: raw,
            expected: null,
          }),
        );
      } else if (rule.format === 'email') {
        if (/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(raw.trim())) continue;
        out.push(
          makeFinding(rule, ctx, {
            where: `${r.code}/${c.path}`,
            cells: [{ row: r.code, col: c.path }],
            actual: raw,
            expected: null,
          }),
        );
      }
    }
  }
  return out;
};
