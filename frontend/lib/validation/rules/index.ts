import type { Rule, RuleType } from '@/types';
import type { RuleEvaluator } from '../context';
import { colCompareRule, colEquals, crossTable, rowCompareRule, rowEquals } from './compare';
import { computedMismatch, minFill, nonNegative, notEmpty, numericFormat, required } from './global';
import { conditionalRequired, format, pairCompare, valueType } from './misc';
import { periodChange, periodCumulative, periodUnchanged } from './period';
import { colSum, rowSum, treeSubset, treeSum } from './sum';

const registry: Record<RuleType, RuleEvaluator> = {
  tree_sum: treeSum,
  tree_subset: treeSubset,
  row_equals: rowEquals,
  row_sum: rowSum,
  row_compare: rowCompareRule,
  col_equals: colEquals,
  col_sum: colSum,
  col_compare: colCompareRule,
  cross_table: crossTable,
  period_cumulative: periodCumulative,
  period_change: periodChange,
  period_unchanged: periodUnchanged,
  conditional_required: conditionalRequired,
  pair_compare: pairCompare,
  value_type: valueType,
  format,
  required,
  non_negative: nonNegative,
  computed_mismatch: computedMismatch,
  not_empty: notEmpty,
  min_fill: minFill,
};

export function evaluatorFor(rule: Rule): RuleEvaluator {
  // global "sonli format" qoidasi format turi bilan saqlanadi, lekin barcha kataklarni ko'radi
  if (rule.type === 'format' && rule.auto && rule.format === 'no_composite') return numericFormat;
  return registry[rule.type];
}

export const RULE_TYPE_LABELS: Record<RuleType, string> = {
  tree_sum: "Σ Yig'indi (daraxt)",
  tree_subset: '⊂ "Shundan" (daraxt)',
  row_equals: 'Qatorlar tengligi',
  row_sum: "Qator = qatorlar yig'indisi",
  row_compare: 'Qatorlarni solishtirish (≤ / ≥)',
  col_equals: 'Ustunlar tengligi',
  col_sum: "Ustun = ustunlar yig'indisi",
  col_compare: 'Ustunlarni solishtirish (≤ / ≥)',
  cross_table: 'Jadvallararo solishtirish',
  period_cumulative: "Yig'ma davr ≥ chorak (flow)",
  period_change: "Oldingi davrga nisbatan o'zgarish (stock)",
  period_unchanged: "O'zgarmagan qiymat",
  conditional_required: 'Shartli majburiy maydon',
  pair_compare: 'Juftlikda a ≤ b',
  value_type: 'Qiymat turi (butun son)',
  format: 'Format (URL, ikki qiymat)',
  required: 'Majburiy katak',
  non_negative: 'Manfiy emas',
  computed_mismatch: 'Hisoblangan qiymat farqi',
  not_empty: "Bo'sh shakl",
  min_fill: "Minimal to'ldirilganlik",
};
