// Tekshiruv dvigateli — UI'dan mustaqil sof TypeScript.
// Kirish: shablon(lar), joriy qiymatlar, oldingi davr, yig'ma davr choraklari, sozlamalar.
// Chiqish: Finding[] (ball — lib/scoring).

import type { Attachment, CellValue, Finding, PeriodKey, ReportTemplate, RowNode, Rule, ScoringSettings, ValueGrid } from '@/types';
import { effectiveRules } from './autoRules';
import type { RuleContext, TemplateData } from './context';
import { exprIdentifiers } from './expr';
import { buildModel, expandColumnPattern, matchColumns, matchRows, type TemplateModel } from './model';
import { cellKey, parseRef } from './refs';
import { resolveGrid } from './resolve';
import { evaluatorFor } from './rules';
import { isPair, valuesEqual } from './values';

export interface TemplateInput {
  template: ReportTemplate;
  values: ValueGrid;
  dynamicRows?: Record<string, RowNode[]>;
  attachments?: Attachment[];
  period?: PeriodKey;
}

export interface ValidateInput {
  current: TemplateInput;
  previous?: TemplateInput | null;
  /** yig'ma davr ichidagi choraklar (masalan H1 uchun Q1, Q2) */
  subPeriods?: TemplateInput[];
  /** shu tashkilot/davrning boshqa shablonlari (cross_table uchun) */
  related?: TemplateInput[];
  settings: ScoringSettings;
}

const modelCache = new WeakMap<ReportTemplate, Map<string, TemplateModel>>();

export function getModel(template: ReportTemplate, dynamicRows?: Record<string, RowNode[]>): TemplateModel {
  const key = dynamicRows ? JSON.stringify(dynamicRows) : '';
  let byDyn = modelCache.get(template);
  if (!byDyn) {
    byDyn = new Map();
    modelCache.set(template, byDyn);
  }
  let m = byDyn.get(key);
  if (!m) {
    m = buildModel(template, dynamicRows);
    if (byDyn.size > 50) byDyn.clear();
    byDyn.set(key, m);
  }
  return m;
}

export function prepare(t: TemplateInput): TemplateData {
  const model = getModel(t.template, t.dynamicRows);
  return {
    template: t.template,
    model,
    raw: t.values,
    grid: resolveGrid(model, t.values),
    period: t.period,
    attachments: t.attachments,
  };
}

/**
 * prepare() ning keshlangan varianti — natija FAQAT O'QISH uchun (qoidalar konteksti, analitika yig'indilari) va
 * kirish qiymatlari o'zgarmas bo'lishi shart (do'kon yozuvlari: har o'zgarishda yangi obyekt).
 * resolveGrid natijasi qiymatlar obyekti × model bo'yicha saqlanadi: analitikada bitta hisobot o'z bahosida, har bir
 * qo'shni shakl bahosida (kontekst), oldingi davr/chorak sifatida va yig'indilarda ~10 marta tayyorlanardi.
 * Kalit — qiymatlar obyekti (WeakMap): yozuv o'zgarsa yangi obyekt keladi, eski kesh GC bilan ketadi.
 */
const resolvedCache = new WeakMap<ValueGrid, Map<TemplateModel, TemplateData['grid']>>();

export function prepareShared(t: TemplateInput): TemplateData {
  const model = getModel(t.template, t.dynamicRows);
  let byModel = resolvedCache.get(t.values);
  if (!byModel) resolvedCache.set(t.values, (byModel = new Map()));
  let grid = byModel.get(model);
  if (!grid) {
    grid = resolveGrid(model, t.values);
    if (byModel.size > 8) byModel.clear();
    byModel.set(model, grid);
  }
  return { template: t.template, model, raw: t.values, grid, period: t.period, attachments: t.attachments };
}

function buildContext(input: ValidateInput): RuleContext {
  // joriy shakl keshlanmaydi: tahrirlovchi (ishchi nusxa) va testlar qiymatlarni joyida o'zgartirib qayta tekshiradi.
  // Kontekst (qo'shni shakllar, oldingi davr, choraklar) har doim do'kondagi o'zgarmas qiymatlardan keladi.
  const cur = prepare(input.current);
  const related = new Map<string, TemplateData>();
  for (const r of input.related ?? []) related.set(r.template.code, prepareShared(r));
  related.set(cur.template.code, cur);
  return {
    cur,
    prev: input.previous ? prepareShared(input.previous) : null,
    subPeriods: (input.subPeriods ?? []).map(prepareShared),
    related,
    settings: input.settings,
  };
}

export function rulesFor(data: TemplateData): Rule[] {
  const rows = data.model.template.rows;
  // dinamik qatorlar ham daraxt qoidalariga kirsin
  const merged = data.model.rows.filter((r) => r.parentCode === null).map((r) => r.node);
  return effectiveRules(data.template, merged.length ? merged : rows);
}

/** Bajarilmagan (istisno otgan) qoida — diagnostika uchun (konstruktordagi «Buzuq» belgisi, e'lon oldi tekshiruvi) */
export interface RuleError {
  ruleId: string;
  message: string;
}

function runRules(rules: Rule[], ctx: RuleContext, errors?: Map<string, RuleError>): Map<string, Finding[]> {
  const out = new Map<string, Finding[]>();
  for (const rule of rules) {
    const ev = evaluatorFor(rule);
    if (!ev) continue;
    try {
      out.set(rule.id, ev(rule, ctx));
      errors?.delete(rule.id);
    } catch (e) {
      // noto'g'ri yozilgan qoida butun tekshiruvni to'xtatmasin — lekin xato yashirilmaydi: chaqiruvchiga qaytariladi
      const message = e instanceof Error ? e.message : String(e);
      if (errors) errors.set(rule.id, { ruleId: rule.id, message });
      else console.warn(`Qoida ${rule.id} bajarilmadi:`, e);
      out.set(rule.id, []);
    }
  }
  return out;
}

function collect(byRule: Map<string, Finding[]>, rules: Rule[]): Finding[] {
  const all: Finding[] = [];
  for (const r of rules) all.push(...(byRule.get(r.id) ?? []));
  // qo'lda yozilgan "no_composite" qoidasi bor joyda global sonli-format topilmasi takrorlanmasin
  const manualBlocks = new Set(all.filter((f) => f.ruleType === 'format' && !f.auto).map((f) => f.where));
  return all.filter((f) => !(f.auto && f.ruleType === 'format' && manualBlocks.has(f.where)));
}

export function validate(input: ValidateInput): { findings: Finding[]; data: TemplateData; ruleErrors: RuleError[] } {
  const ctx = buildContext(input);
  const rules = rulesFor(ctx.cur);
  const errors = new Map<string, RuleError>();
  const findings = collect(runRules(rules, ctx, errors), rules);
  return { findings, data: ctx.cur, ruleErrors: [...errors.values()] };
}

/** Bir tashkilotning bir davrdagi barcha shablonlarini birga tekshiradi (cross_table ishlashi uchun) */
export function validateSet(args: {
  inputs: TemplateInput[];
  previous?: Record<string, TemplateInput | undefined>;
  subPeriods?: Record<string, TemplateInput[] | undefined>;
  settings: ScoringSettings;
}): Record<string, Finding[]> {
  const out: Record<string, Finding[]> = {};
  for (const cur of args.inputs) {
    const code = cur.template.code;
    out[code] = validate({
      current: cur,
      previous: args.previous?.[code] ?? null,
      subPeriods: args.subPeriods?.[code] ?? [],
      related: args.inputs.filter((i) => i !== cur),
      settings: args.settings,
    }).findings;
  }
  return out;
}

/* ───────────────────── qoida → kataklar indeksi ───────────────────── */

export type RuleDeps = { all: true } | { all: false; cells: Set<string>; external: boolean };

export function ruleDeps(rule: Rule, model: TemplateModel): RuleDeps {
  const cells = new Set<string>();
  const add = (rows: string[], cols: string[]) => {
    for (const r of rows) for (const c of cols) cells.add(cellKey(r, c));
  };
  const colPaths = (p: Rule['columns']) => matchColumns(model, p).map((c) => c.path);
  const rowCodes = (p: Rule['rows']) => matchRows(model, p).map((r) => r.code);
  const identCols = (expr: string) => {
    try {
      return exprIdentifiers(expr).flatMap((id) => expandColumnPattern(model, id).map((c) => c.path));
    } catch {
      return [];
    }
  };
  switch (rule.type) {
    case 'row_equals':
    case 'row_compare':
      add([rule.left!, rule.right!].filter(Boolean), colPaths(rule.columns));
      return { all: false, cells, external: false };
    case 'row_sum':
      add([rule.target!, ...(rule.of ?? [])].filter(Boolean), colPaths(rule.columns));
      return { all: false, cells, external: false };
    case 'col_equals':
    case 'col_compare':
      add(rowCodes(rule.rows), [...identCols(rule.left ?? ''), ...identCols(rule.right ?? '')]);
      return { all: false, cells, external: false };
    case 'col_sum':
      add(rowCodes(rule.rows), [rule.target!, ...(rule.of ?? []).flatMap((p) => expandColumnPattern(model, p).map((c) => c.path))]);
      return { all: false, cells, external: false };
    case 'tree_sum':
    case 'tree_subset': {
      const p = model.rowByCode.get(rule.target!);
      add(p ? [p.code, ...p.childCodes] : [], colPaths('*'));
      return { all: false, cells, external: false };
    }
    case 'cross_table': {
      let external = false;
      for (const ref of [rule.left, rule.right]) {
        if (!ref) continue;
        const r = parseRef(ref, model.code);
        if (r.template && r.template !== model.code) external = true;
        else if (r.col) cells.add(cellKey(r.row, r.col));
      }
      return { all: false, cells, external };
    }
    case 'conditional_required':
      add(
        matchRows(model, rule.rows, { leafOnly: true }).map((r) => r.code),
        [...identCols(rule.if ?? ''), ...(rule.then ?? '').split('|').map((s) => s.trim())],
      );
      return { all: false, cells, external: false };
    case 'pair_compare':
    case 'value_type':
      add(rowCodes(rule.rows), colPaths(rule.columns));
      return { all: false, cells, external: false };
    case 'format':
      if (rule.auto) return { all: true };
      add(rowCodes(rule.rows), colPaths(rule.columns));
      return { all: false, cells, external: false };
    case 'period_change':
    case 'period_unchanged': {
      const r = parseRef(rule.cell ?? '*/*', model.code);
      add(r.row === '*' ? model.rows.map((x) => x.code) : [r.row], colPaths(r.col ?? '*'));
      return { all: false, cells, external: false };
    }
    default:
      return { all: true };
  }
}

/**
 * Jonli tahrir uchun: har bir katak o'zgarishida faqat shu katakka (yoki undan hisoblanadigan
 * kataklarga) tegishli qoidalar qayta bajariladi.
 */
export class IncrementalValidator {
  private ctx: RuleContext;
  private rules: Rule[];
  private deps = new Map<string, RuleDeps>();
  private byRule: Map<string, Finding[]>;
  private input: ValidateInput;
  private errors = new Map<string, RuleError>();

  constructor(input: ValidateInput) {
    this.input = input;
    this.ctx = buildContext(input);
    this.rules = rulesFor(this.ctx.cur);
    for (const r of this.rules) this.deps.set(r.id, ruleDeps(r, this.ctx.cur.model));
    this.byRule = runRules(this.rules, this.ctx, this.errors);
  }

  get findings(): Finding[] {
    return collect(this.byRule, this.rules);
  }

  /** bajarilmagan qoidalar (oxirgi hisob bo'yicha) */
  get ruleErrors(): RuleError[] {
    return [...this.errors.values()];
  }

  get data(): TemplateData {
    return this.ctx.cur;
  }

  get ruleCount(): number {
    return this.rules.length;
  }

  /** Qiymatlar yangilanganda: o'zgargan samarali kataklar bo'yicha ta'sirlangan qoidalarni qayta hisoblaydi */
  update(values: ValueGrid, attachments?: Attachment[]): { findings: Finding[]; rerun: number } {
    const before = this.ctx.cur.grid.values;
    const next = prepare({ ...this.input.current, values, attachments: attachments ?? this.input.current.attachments });
    const changed = diffGrids(before, next.grid.values);
    this.ctx = { ...this.ctx, cur: next, related: new Map(this.ctx.related).set(next.template.code, next) };
    this.input = { ...this.input, current: { ...this.input.current, values } };
    const affected = this.rules.filter((r) => {
      const d = this.deps.get(r.id)!;
      if (d.all) return true;
      for (const k of changed) if (d.cells.has(k)) return true;
      return false;
    });
    const res = runRules(affected, this.ctx, this.errors);
    for (const [id, f] of res) this.byRule.set(id, f);
    return { findings: this.findings, rerun: affected.length };
  }
}

function sameValue(a: CellValue | undefined, b: CellValue | undefined): boolean {
  if (isPair(a) && isPair(b)) return a.a === b.a && a.b === b.b;
  if (typeof a === 'number' || typeof b === 'number') return a === b;
  return valuesEqual(a, b);
}

function diffGrids(a: ValueGrid, b: ValueGrid): Set<string> {
  const out = new Set<string>();
  const rows = new Set([...Object.keys(a), ...Object.keys(b)]);
  for (const r of rows) {
    const ca = a[r] ?? {};
    const cb = b[r] ?? {};
    const cols = new Set([...Object.keys(ca), ...Object.keys(cb)]);
    for (const c of cols) {
      // qat'iy tenglik: 0.001 dan kichik o'zgarish ham (masalan butun son qoidasi uchun) qoidani qayta ishga tushiradi
      if (!sameValue(ca[c] as CellValue, cb[c] as CellValue)) out.add(cellKey(r, c));
    }
  }
  return out;
}
