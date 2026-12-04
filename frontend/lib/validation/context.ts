import type {
  Attachment,
  CellValue,
  Finding,
  PeriodKey,
  ReportTemplate,
  Rule,
  ScoringSettings,
  ValueGrid,
} from '@/types';
import type { TemplateModel } from './model';
import { formatRef } from './refs';
import type { ResolvedGrid } from './resolve';

export interface TemplateData {
  template: ReportTemplate;
  model: TemplateModel;
  raw: ValueGrid;
  grid: ResolvedGrid;
  period?: PeriodKey;
  attachments?: Attachment[];
}

export interface RuleContext {
  cur: TemplateData;
  /** oldingi davr (stock ko'rsatkichlar solishtiruvi uchun) */
  prev?: TemplateData | null;
  /** yig'ma davr ichidagi choraklar (flow ko'rsatkichlar uchun) */
  subPeriods: TemplateData[];
  /** shu tashkilot/davrning boshqa shablonlari (cross_table) — kod bo'yicha */
  related: Map<string, TemplateData>;
  settings: ScoringSettings;
}

export type RuleEvaluator = (rule: Rule, ctx: RuleContext) => Finding[];

export function effectivePenalty(rule: Rule, template: ReportTemplate, settings: ScoringSettings): number {
  if (rule.severity === 'block' || rule.severity === 'info') return 0;
  const override = template.autoRuleOverrides?.[rule.id]?.penalty;
  if (override !== undefined) return override;
  if (rule.penalty !== undefined) return rule.penalty;
  const tpl = template.scoring.severityPenalty?.[rule.severity];
  if (tpl !== undefined) return tpl;
  return settings.severity[rule.severity]?.penalty ?? 0;
}

export function makeFinding(
  rule: Rule,
  ctx: RuleContext,
  f: {
    where: string;
    cells: { template?: string; row: string; col?: string | null }[];
    expected: CellValue | null;
    actual: CellValue | null;
    message?: string;
    autoFix?: Finding['autoFix'];
  },
): Finding {
  const tpl = ctx.cur.template;
  const diff = typeof f.actual === 'number' && typeof f.expected === 'number' ? round(f.actual - f.expected) : null;
  // topilma qaysi qiymatlar uchun chiqqani: asoslash izohi shu qiymatlarga bog'lanadi (qiymat o'zgarsa — izoh eskiradi).
  // Faqat shu shakldagi aniq kataklar olinadi: ular qoidaning bog'liqliklari ichida, shuning uchun
  // inkremental va to'liq tekshiruv bir xil muhr beradi.
  const own = f.cells.filter((c) => (c.template ?? tpl.code) === tpl.code && c.col).map((c) => ctx.cur.grid.values[c.row]?.[c.col!] ?? null);
  return {
    key: `${rule.id}@${f.where}`,
    ruleId: rule.id,
    ruleType: rule.type,
    templateCode: tpl.code,
    severity: rule.severity,
    penalty: effectivePenalty(rule, tpl, ctx.settings),
    cells: f.cells.map((c) => formatRef(c.template ?? tpl.code, c.row, c.col ?? null)),
    where: f.where,
    expected: f.expected,
    actual: f.actual,
    diff,
    message: f.message ?? rule.message,
    autoFix: f.autoFix,
    auto: rule.auto,
    stamp: findingStamp(f.actual, f.expected, own),
  };
}

/** Topilma qiymatlari muhri — qisqa FNV-1a xesh (saqlash uchun ixcham, solishtirish uchun yetarli) */
export function findingStamp(actual: CellValue | null, expected: CellValue | null, cells: (CellValue | null)[] = []): string {
  const s = JSON.stringify([actual ?? null, expected ?? null, cells]);
  let h = 0x811c9dc5;
  for (let i = 0; i < s.length; i++) {
    h ^= s.charCodeAt(i);
    h = Math.imul(h, 0x01000193);
  }
  return (h >>> 0).toString(36);
}

function round(v: number) {
  return Math.round(v * 1e6) / 1e6;
}

export function val(data: TemplateData, row: string, col: string): CellValue {
  return data.grid.values[row]?.[col] ?? null;
}
