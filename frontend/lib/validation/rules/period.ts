// period_cumulative, period_change, period_unchanged
//
// flow ko'rsatkichlar: yig'ma davr (H1, Y) qiymati uning ichidagi har bir chorakdan kichik bo'lmaydi.
// stock ko'rsatkichlar: "davr oxiriga holatiga" — oldingi davr bilan solishtiriladi.

import type { CellValue, PeriodKey, Rule } from '@/types';
import { makeFinding, val, type RuleContext, type RuleEvaluator } from '../context';
import { cellKind, cellMeasure, matchColumns, matchRows } from '../model';
import { parseRef } from '../refs';
import { formatNumber, isPair, num, pctChange } from '../values';
import { compare } from './compare';

export function periodLabel(p?: PeriodKey | string): string {
  if (!p) return '';
  const m = /^(\d{4})-(Q|H|Y)(\d)?$/.exec(p);
  if (!m) return p;
  if (m[2] === 'Q') return `${m[3]}-chorak`;
  if (m[2] === 'H') return m[3] === '1' ? 'yarim yillik' : '2-yarim yillik';
  return 'yillik';
}

function ge(a: CellValue, b: CellValue): boolean | null {
  const na = num(a);
  const nb = num(b);
  if (na !== null && nb !== null) return compare('>=', na, nb);
  if (isPair(a) && isPair(b)) {
    const parts: boolean[] = [];
    if (a.a !== null && b.a !== null) parts.push(compare('>=', a.a, b.a));
    if (a.b !== null && b.b !== null) parts.push(compare('>=', a.b, b.b));
    return parts.length ? parts.every(Boolean) : null;
  }
  return null;
}

function fmt(v: CellValue): string {
  if (typeof v === 'number') return formatNumber(v);
  if (isPair(v)) return `${v.a ?? ''}/${v.b ?? ''}`;
  return String(v ?? '');
}

export const periodCumulative: RuleEvaluator = (rule, ctx) => {
  if (!ctx.subPeriods.length) return [];
  const { model } = ctx.cur;
  const cols = matchColumns(model, rule.columns);
  const rows = rule.rows ? matchRows(model, rule.rows) : model.rows.filter((r) => !r.isAuto);
  const out = [];
  for (const r of rows) {
    for (const c of cols) {
      if (cellMeasure(model, r.code, c.path) !== 'flow') continue;
      if (cellKind(model, r.code, c.path) === 'disabled') continue;
      const cur = val(ctx.cur, r.code, c.path);
      for (const sub of ctx.subPeriods) {
        const q = val(sub, r.code, c.path);
        const ok = ge(cur, q);
        if (ok === null || ok) continue;
        out.push(
          makeFinding(rule, ctx, {
            where: `${r.code}/${c.path}`,
            cells: [{ row: r.code, col: c.path }],
            actual: cur,
            expected: q,
            message: `${rule.message}: ${periodLabel(ctx.cur.period)} ${fmt(cur)} < ${periodLabel(sub.period)} ${fmt(q)}`,
          }),
        );
      }
    }
  }
  return out;
};

function cellsOf(rule: Rule, ctx: RuleContext) {
  const { model } = ctx.cur;
  if (!rule.cell) return [];
  const ref = parseRef(rule.cell, model.code);
  const rows = ref.row === '*' ? model.rows.filter((r) => !r.isAuto) : matchRows(model, ref.row);
  const cols = matchColumns(model, ref.col ?? '*');
  const out: { row: string; col: string }[] = [];
  for (const r of rows) for (const c of cols) if (cellKind(model, r.code, c.path) !== 'disabled') out.push({ row: r.code, col: c.path });
  return out;
}

export const periodChange: RuleEvaluator = (rule, ctx) => {
  if (!ctx.prev) return [];
  const max = rule.maxChange ?? 0.1;
  const out = [];
  for (const { row, col } of cellsOf(rule, ctx)) {
    const cur = num(val(ctx.cur, row, col));
    const prev = num(val(ctx.prev, row, col));
    if (cur === null || prev === null) continue;
    const ch = pctChange(cur, prev);
    if (ch === null || Math.abs(ch) <= max + 1e-9) continue;
    out.push(
      makeFinding(rule, ctx, {
        where: `${row}/${col}`,
        cells: [{ row, col }],
        actual: cur,
        expected: prev,
        message: `${rule.message} (${ch > 0 ? '+' : ''}${(ch * 100).toFixed(1).replace('.', ',')}%: ${formatNumber(prev)} → ${formatNumber(cur)})`,
      }),
    );
  }
  return out;
};

export const periodUnchanged: RuleEvaluator = (rule, ctx) => {
  if (!ctx.prev) return [];
  const out = [];
  for (const { row, col } of cellsOf(rule, ctx)) {
    const cur = num(val(ctx.cur, row, col));
    const prev = num(val(ctx.prev, row, col));
    if (cur === null || prev === null || cur === 0) continue;
    if (cur !== prev) continue;
    out.push(
      makeFinding(rule, ctx, {
        where: `${row}/${col}`,
        cells: [{ row, col }],
        actual: cur,
        expected: prev,
      }),
    );
  }
  return out;
};
