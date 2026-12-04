// row_equals, row_compare, col_equals, col_compare, cross_table
// Umumiy qoida: ikkala operanddan biri bo'sh / NA bo'lsa qoida ishlamaydi.

import type { CellValue, CompareOp, Rule } from '@/types';
import { makeFinding, val, type RuleContext, type RuleEvaluator } from '../context';
import { evalExpr, resolveColumnIdent } from '../expr';
import { cellKind, matchColumns, matchRows } from '../model';
import { parseRef } from '../refs';
import { EPS, isPair, num } from '../values';

export function compare(op: CompareOp, a: number, b: number): boolean {
  switch (op) {
    case '==':
      return Math.abs(a - b) <= EPS;
    case '!=':
      return Math.abs(a - b) > EPS;
    case '<':
      return a < b - EPS;
    case '<=':
      return a <= b + EPS;
    case '>':
      return a > b + EPS;
    case '>=':
      return a >= b - EPS;
  }
}

/** Sonli yoki juftlik qiymatlarni solishtiradi. Juftlikda har bir komponent alohida. */
function compareValues(op: CompareOp, a: CellValue, b: CellValue): boolean | null {
  const na = num(a);
  const nb = num(b);
  if (na !== null && nb !== null) return compare(op, na, nb);
  if (isPair(a) && isPair(b)) {
    const parts: boolean[] = [];
    if (a.a !== null && b.a !== null) parts.push(compare(op, a.a, b.a));
    if (a.b !== null && b.b !== null) parts.push(compare(op, a.b, b.b));
    return parts.length ? parts.every(Boolean) : null;
  }
  return null;
}

const rowCompare = (op: CompareOp) => (rule: Rule, ctx: RuleContext) => {
  const { model } = ctx.cur;
  const out = [];
  if (!rule.left || !rule.right) return [];
  for (const c of matchColumns(model, rule.columns)) {
    if (cellKind(model, rule.left, c.path) === 'disabled' || cellKind(model, rule.right, c.path) === 'disabled') continue;
    const a = val(ctx.cur, rule.left, c.path);
    const b = val(ctx.cur, rule.right, c.path);
    const ok = compareValues(op, a, b);
    if (ok === null || ok) continue;
    out.push(
      makeFinding(rule, ctx, {
        where: `${rule.left}/${c.path}`,
        cells: [
          { row: rule.left, col: c.path },
          { row: rule.right, col: c.path },
        ],
        actual: a,
        expected: b,
      }),
    );
  }
  return out;
};

export const rowEquals: RuleEvaluator = (rule, ctx) => rowCompare('==')(rule, ctx);
export const rowCompareRule: RuleEvaluator = (rule, ctx) => rowCompare((rule.op as CompareOp) ?? '==')(rule, ctx);

/** Ustun operandi — ustun yo'li yoki ifoda ("plan * 3") */
export function evalColumnOperand(ctx: RuleContext, row: string, operand: string): CellValue {
  const { model } = ctx.cur;
  if (model.columnByPath.has(operand)) return val(ctx.cur, row, operand);
  const exists = (p: string) => model.columnByPath.has(p);
  const v = evalExpr(operand, (id) => {
    const path = resolveColumnIdent(id, '', exists);
    return path ? val(ctx.cur, row, path) : null;
  });
  if (typeof v === 'number' || isPair(v)) return v;
  return null;
}

function operandCols(ctx: RuleContext, operand: string): string[] {
  const { model } = ctx.cur;
  if (model.columnByPath.has(operand)) return [operand];
  return (operand.match(/[A-Za-z_][A-Za-z0-9_.]*/g) ?? []).filter((id) => model.columnByPath.has(id));
}

const colCompare = (op: CompareOp) => (rule: Rule, ctx: RuleContext) => {
  const { model } = ctx.cur;
  if (!rule.left || !rule.right) return [];
  const leftCols = operandCols(ctx, rule.left);
  const rightCols = operandCols(ctx, rule.right);
  const out = [];
  for (const r of matchRows(model, rule.rows)) {
    const involved = [...leftCols, ...rightCols];
    if (involved.some((c) => cellKind(model, r.code, c) === 'disabled')) continue;
    const a = evalColumnOperand(ctx, r.code, rule.left);
    const b = evalColumnOperand(ctx, r.code, rule.right);
    const ok = compareValues(op, a, b);
    if (ok === null || ok) continue;
    out.push(
      makeFinding(rule, ctx, {
        where: r.code,
        cells: involved.map((c) => ({ row: r.code, col: c })),
        actual: a,
        expected: b,
      }),
    );
  }
  return out;
};

export const colEquals: RuleEvaluator = (rule, ctx) => colCompare('==')(rule, ctx);
export const colCompareRule: RuleEvaluator = (rule, ctx) => colCompare((rule.op as CompareOp) ?? '==')(rule, ctx);

export const crossTable: RuleEvaluator = (rule, ctx) => {
  if (!rule.left || !rule.right) return [];
  const own = ctx.cur.template.code;
  const L = parseRef(rule.left, own);
  const R = parseRef(rule.right, own);
  const ld = L.template ? ctx.related.get(L.template) : ctx.cur;
  const rd = R.template ? ctx.related.get(R.template) : ctx.cur;
  if (!ld || !rd || !L.col || !R.col) return [];
  const a = val(ld, L.row, L.col);
  const b = val(rd, R.row, R.col);
  const ok = compareValues((rule.op as CompareOp) ?? '==', a, b);
  if (ok === null || ok) return [];
  const ownRef = L.template === own ? L : R.template === own ? R : L;
  return [
    makeFinding(rule, ctx, {
      where: `${ownRef.row}/${ownRef.col}`,
      cells: [
        { template: L.template ?? own, row: L.row, col: L.col },
        { template: R.template ?? own, row: R.row, col: R.col },
      ],
      actual: a,
      expected: b,
    }),
  ];
};
