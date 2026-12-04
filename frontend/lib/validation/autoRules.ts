// Daraxtdan (Σ, "shundan", "teng bo'lishi kerak") va global sozlamadan kelib chiqadigan qoidalar.
// Konstruktorda "avtomatik" belgisi bilan ko'rinadi: ballini o'zgartirish mumkin, o'chirish mumkin emas.

import type { ReportTemplate, Rule, RowNode, Severity } from '@/types';

function walk(rows: RowNode[], fn: (r: RowNode) => void) {
  for (const r of rows) {
    fn(r);
    if (r.children) walk(r.children, fn);
  }
}

export function treeRules(template: ReportTemplate, rows: RowNode[] = template.rows): Rule[] {
  const code = template.code;
  const out: Rule[] = [];
  const explicitEq = new Set(
    template.rules.filter((r) => r.type === 'row_equals').flatMap((r) => [`${r.left}=${r.right}`, `${r.right}=${r.left}`]),
  );
  walk(rows, (r) => {
    const hasKids = Boolean(r.children?.length);
    const rel = r.childrenRelation ?? (hasKids ? 'none' : undefined);
    if (hasKids && rel === 'sum' && r.aggregateMode !== 'auto') {
      out.push({
        id: `${code}-AUTO-SUM-${r.code}`,
        type: 'tree_sum',
        target: r.code,
        columns: '*',
        severity: 'error',
        message: `"${r.code}. ${r.label}" bolalar yig'indisiga teng emas`,
        auto: true,
      });
    }
    if (hasKids && rel === 'subset') {
      out.push({
        id: `${code}-AUTO-SUB-${r.code}`,
        type: 'tree_subset',
        target: r.code,
        columns: '*',
        severity: 'error',
        message: `"Shundan" qatori "${r.code}. ${r.label}" dan oshmasligi kerak`,
        auto: true,
      });
    }
    if (r.mustEqualRow && !explicitEq.has(`${r.code}=${r.mustEqualRow}`)) {
      out.push({
        id: `${code}-AUTO-EQ-${r.code}`,
        type: 'row_equals',
        left: r.code,
        right: r.mustEqualRow,
        columns: '*',
        severity: 'error',
        message: `"${r.code}. ${r.label}" ${r.mustEqualRow}-qatorga teng bo'lishi kerak`,
        auto: true,
      });
    }
  });
  return out;
}

export function globalRules(template: ReportTemplate): Rule[] {
  const code = template.code;
  return [
    { id: `${code}-G-REQ`, type: 'required', severity: 'error', message: "Majburiy katak to'ldirilmagan", auto: true },
    { id: `${code}-G-NEG`, type: 'non_negative', severity: 'error', message: "Manfiy qiymat bo'lishi mumkin emas", auto: true },
    { id: `${code}-G-NUM`, type: 'format', format: 'no_composite', severity: 'block', message: "Sonli katakka noto'g'ri qiymat", auto: true },
    { id: `${code}-G-CALC`, type: 'computed_mismatch', severity: 'info', message: 'Import qilingan jami formula natijasidan farq qiladi', auto: true },
    { id: `${code}-G-EMPTY`, type: 'not_empty', severity: 'block', message: "Shakl bo'sh: kamida bitta ko'rsatkich kiritilishi kerak", auto: true },
    { id: `${code}-G-FILL`, type: 'min_fill', severity: 'warning', message: "Shakl kam to'ldirilgan", auto: true },
  ];
}

export function applyOverrides(template: ReportTemplate, rules: Rule[]): Rule[] {
  const ov = template.autoRuleOverrides ?? {};
  return rules.map((r) => {
    const o = ov[r.id];
    if (!o) return r;
    return { ...r, severity: (o.severity ?? r.severity) as Severity, penalty: o.penalty ?? r.penalty };
  });
}

/** Shablonning amaldagi barcha qoidalari: avtomatik + qo'lda yozilgan (yoqilganlari) */
export function effectiveRules(template: ReportTemplate, rows?: RowNode[]): Rule[] {
  const tree = applyOverrides(template, treeRules(template, rows));
  const global = applyOverrides(template, globalRules(template));
  const manual = template.rules.filter((r) => r.enabled !== false);
  return [...tree, ...manual, ...global];
}
