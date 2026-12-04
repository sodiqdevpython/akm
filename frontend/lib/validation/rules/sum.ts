// row_sum, col_sum, tree_sum (Σ), tree_subset ("shundan")
//
// Bo'sh qiymatlar:
//  • nishon (ota/target) bo'sh bo'lsa — qoida ishlamaydi;
//  • aniq nomlangan operand bo'sh bo'lsa — ishlamaydi (masalan J6 "amaldagi.stavka" hali to'ldirilmagan);
//  • guruh (wildcard "toifa.*" yoki daraxt bolalari) ichidagi bo'sh kataklar 0 deb olinadi,
//    hammasi bo'sh bo'lsa — ishlamaydi.

import type { CellValue, Rule } from '@/types';
import { makeFinding, val, type RuleContext, type RuleEvaluator } from '../context';
import { cellKind, expandColumnPattern, matchColumns, matchRows, type TemplateModel } from '../model';
import { isWildcard } from '../refs';
import { approxEqual, formatNumber, isNumericType, num } from '../values';
import { compare } from './compare';

function groupSum(values: CellValue[]): number | null {
  let any = false;
  let s = 0;
  for (const v of values) {
    const n = num(v);
    if (n !== null) {
      any = true;
      s += n;
    }
  }
  return any ? Math.round(s * 1e6) / 1e6 : null;
}

function numericCols(model: TemplateModel, pattern: Rule['columns']) {
  return matchColumns(model, pattern).filter((c) => isNumericType(c.valueType) && c.valueType !== 'pair');
}

export const rowSum: RuleEvaluator = (rule, ctx) => {
  const { model } = ctx.cur;
  if (!rule.target || !rule.of?.length) return [];
  const out = [];
  for (const c of numericCols(model, rule.columns)) {
    if (cellKind(model, rule.target, c.path) === 'disabled') continue;
    const t = num(val(ctx.cur, rule.target, c.path));
    if (t === null) continue;
    const parts = rule.of.map((r) => num(val(ctx.cur, r, c.path)));
    if (parts.some((p) => p === null)) continue;
    const s = parts.reduce<number>((a, b) => a + (b ?? 0), 0);
    if (approxEqual(t, s)) continue;
    out.push(
      makeFinding(rule, ctx, {
        where: `${rule.target}/${c.path}`,
        cells: [rule.target, ...rule.of].map((r) => ({ row: r, col: c.path })),
        actual: t,
        expected: round(s),
        autoFix: { label: `Yig'indini qo'yish (${formatNumber(s)})`, patches: [{ row: rule.target, col: c.path, value: round(s) }] },
      }),
    );
  }
  return out;
};

export const colSum: RuleEvaluator = (rule, ctx) => {
  const { model } = ctx.cur;
  if (!rule.target || !rule.of?.length) return [];
  const out = [];
  for (const r of matchRows(model, rule.rows)) {
    if (cellKind(model, r.code, rule.target) === 'disabled') continue;
    const t = num(val(ctx.cur, r.code, rule.target));
    if (t === null) continue;
    let s = 0;
    let skip = false;
    const cols: string[] = [];
    for (const p of rule.of) {
      // "toifa.*" yoki "toifa" (guruh ustun) — guruh barglari yig'indisi
      if (isWildcard(p) || !model.leafColumns.some((c) => c.path === p)) {
        const group = expandColumnPattern(model, p).map((c) => c.path);
        cols.push(...group);
        const g = groupSum(group.map((c) => val(ctx.cur, r.code, c)));
        if (g === null) {
          skip = true;
          break;
        }
        s += g;
      } else {
        cols.push(p);
        const v = num(val(ctx.cur, r.code, p));
        if (v === null) {
          skip = true;
          break;
        }
        s += v;
      }
    }
    if (skip || approxEqual(t, s)) continue;
    out.push(
      makeFinding(rule, ctx, {
        where: r.code,
        cells: [rule.target, ...cols].map((c) => ({ row: r.code, col: c })),
        actual: t,
        expected: round(s),
      }),
    );
  }
  return out;
};

function round(v: number) {
  return Math.round(v * 1e6) / 1e6;
}

/** Daraxt: ota qator (rule.target) = Σ bolalar, har bir barg ustun bo'yicha */
export const treeSum: RuleEvaluator = (rule, ctx) => {
  const { model } = ctx.cur;
  const parent = rule.target ? model.rowByCode.get(rule.target) : undefined;
  if (!parent || !parent.childCodes.length) return [];
  const out = [];
  for (const c of numericCols(model, rule.columns)) {
    if (c.computed) continue; // hisoblanadigan ustunlar barglardan kelib chiqadi — takroriy topilma bermaslik uchun
    if (cellKind(model, parent.code, c.path) === 'disabled') continue;
    const p = num(val(ctx.cur, parent.code, c.path));
    if (p === null) continue;
    const s = groupSum(parent.childCodes.map((cc) => val(ctx.cur, cc, c.path)));
    if (s === null || approxEqual(p, s)) continue;
    out.push(
      makeFinding(rule, ctx, {
        where: `${parent.code}/${c.path}`,
        cells: [parent.code, ...parent.childCodes].map((r) => ({ row: r, col: c.path })),
        actual: p,
        expected: s,
        message: `${rule.message}: kiritilgan ${formatNumber(p)}, bolalar yig'indisi ${formatNumber(s)}, farq ${formatNumber(round(p - s))}`,
        autoFix: { label: `Σ ni to'g'rilash (${formatNumber(s)})`, patches: [{ row: parent.code, col: c.path, value: s }] },
      }),
    );
  }
  return out;
};

/** Daraxt: "shundan" — har bir bola ≤ ota */
export const treeSubset: RuleEvaluator = (rule, ctx) => {
  const { model } = ctx.cur;
  const parent = rule.target ? model.rowByCode.get(rule.target) : undefined;
  if (!parent) return [];
  const out = [];
  for (const c of numericCols(model, rule.columns)) {
    if (c.computed) continue;
    const p = num(val(ctx.cur, parent.code, c.path));
    if (p === null) continue;
    for (const cc of parent.childCodes) {
      if (cellKind(model, cc, c.path) === 'disabled') continue;
      const v = num(val(ctx.cur, cc, c.path));
      if (v === null || compare('<=', v, p)) continue;
      out.push(
        makeFinding(rule, ctx, {
          where: `${cc}/${c.path}`,
          cells: [
            { row: cc, col: c.path },
            { row: parent.code, col: c.path },
          ],
          actual: v,
          expected: p,
          message: `${rule.message}: "shundan" ${formatNumber(v)} > umumiy ${formatNumber(p)}`,
        }),
      );
    }
  }
  return out;
};

export function sumStatus(ctx: RuleContext, parentCode: string, colPath: string) {
  const parent = ctx.cur.model.rowByCode.get(parentCode);
  if (!parent) return null;
  const p = num(val(ctx.cur, parentCode, colPath));
  const s = groupSum(parent.childCodes.map((cc) => val(ctx.cur, cc, colPath)));
  return { entered: p, sum: s };
}
