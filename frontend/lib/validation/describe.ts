// Qoidani o'qiladigan ifodaga aylantiradi: J1:2/* == J1:1/*

import type { Rule } from '@/types';

const cols = (c: Rule['columns']) => (c === undefined ? '*' : Array.isArray(c) ? (c.length === 1 ? c[0] : `{${c.join(', ')}}`) : c);
const rows = (r: Rule['rows']) => (r === undefined ? '*' : Array.isArray(r) ? (r.length === 1 ? r[0] : `{${r.join(', ')}}`) : r);
const opSym = (op?: string) => (op === 'a<=b' ? 'a ≤ b' : op === 'a>=b' ? 'a ≥ b' : op ?? '==');

export function ruleExpression(rule: Rule, code: string): string {
  const T = code;
  switch (rule.type) {
    case 'tree_sum':
      return `${T}:${rule.target}/* == Σ bolalar(${rule.target})/*`;
    case 'tree_subset':
      return `${T}:${rule.target}.*/* ≤ ${T}:${rule.target}/*`;
    case 'row_equals':
      return `${T}:${rule.left}/${cols(rule.columns)} == ${T}:${rule.right}/${cols(rule.columns)}`;
    case 'row_compare':
      return `${T}:${rule.left}/${cols(rule.columns)} ${opSym(rule.op)} ${T}:${rule.right}/${cols(rule.columns)}`;
    case 'row_sum':
      return `${T}:${rule.target}/${cols(rule.columns)} == Σ(${(rule.of ?? []).join(', ')})/${cols(rule.columns)}`;
    case 'col_equals':
      return `${T}:${rows(rule.rows)}/${rule.left} == ${T}:${rows(rule.rows)}/${rule.right}`;
    case 'col_compare':
      return `${T}:${rows(rule.rows)}/${rule.left} ${opSym(rule.op)} ${rule.right}`;
    case 'col_sum':
      return `${T}:${rows(rule.rows)}/${rule.target} == Σ(${(rule.of ?? []).join(', ')})`;
    case 'cross_table':
      return `${rule.left} ${opSym(rule.op)} ${rule.right}`;
    case 'period_cumulative':
      return `${T}: yig'ma davr (flow) ≥ har bir chorak`;
    case 'period_change':
      return `|Δ ${rule.cell}| ≤ ${Math.round((rule.maxChange ?? 0.1) * 100)}% (oldingi davrga nisbatan)`;
    case 'period_unchanged':
      return `${rule.cell} ≠ oldingi davr`;
    case 'conditional_required':
      return `agar (${rule.if}) → ${rule.then} majburiy`;
    case 'pair_compare':
      return `${T}:${rows(rule.rows)}/* juftlikda ${opSym(rule.op)}`;
    case 'value_type':
      return `butun son: ${T}:${rows(rule.rows)}/${cols(rule.columns)}`;
    case 'format':
      return rule.format === 'url' ? `URL formati: ${cols(rule.columns)}` : rule.format === 'no_composite' ? `bitta katak — bitta qiymat: ${cols(rule.columns)}` : `format ${rule.format}: ${cols(rule.columns)}`;
    case 'required':
      return 'majburiy kataklar ≠ bo\'sh';
    case 'non_negative':
      return 'barcha sonlar ≥ 0';
    case 'computed_mismatch':
      return 'import qilingan jami == formula';
    case 'not_empty':
      return "to'ldirilgan kataklar ≥ 1";
    case 'min_fill':
      return "to'ldirilgan qatorlar ≥ 50% (yoki oldingi davr darajasida)";
  }
}
