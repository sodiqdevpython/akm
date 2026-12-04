// E'lon qilishdan oldingi tekshiruv (konstruktor diagnostikasi) — sof funksiya, UI'dan mustaqil.
// Shablon tuzilmasi va qo'lda yozilgan qoidalardagi buzuq joylarni topadi: yo'q qator/ustunga havola,
// tahlil qilinmaydigan formula, bo'sh "kimlar to'ldiradi", takroriy kodlar, bo'sh nomlar va h.k.
// Xato (error) bo'lsa shablonni e'lon qilib bo'lmaydi; ogohlantirish (warning) faqat ko'rsatiladi.

import type { ReportTemplate, Rule, RowNode, ScoringSettings, ValueGrid, ColumnNode } from '@/types';
import { exprIdentifiers, resolveColumnIdent } from './expr';
import { validate } from './engine';
import { buildModel, expandColumnPattern, type TemplateModel } from './model';
import { parseRef } from './refs';
import { parseRowFormula } from './resolve';

export type PrecheckLevel = 'error' | 'warning';

export type PrecheckTarget =
  | { tab: 'structure'; kind?: 'row' | 'col'; id?: string }
  | { tab: 'rules'; ruleId: string }
  | { tab: 'scoring' };

export interface PrecheckIssue {
  /** barqaror kalit (masalan o'chirishdan oldin/keyin solishtirish uchun) */
  key: string;
  level: PrecheckLevel;
  message: string;
  target: PrecheckTarget;
  /** qoida bilan bog'liq muammo bo'lsa — qoida identifikatori */
  ruleId?: string;
}

export interface PrecheckOptions {
  /** boshqa shablonlar (cross_table havolalarini tekshirish uchun) */
  templates?: ReportTemplate[];
  /** berilsa — qoidalar sinov qiymatlarida ishga tushiriladi va bajarilmagan qoidalar xato sifatida qaytadi */
  settings?: ScoringSettings;
  values?: ValueGrid;
  dynamicRows?: Record<string, RowNode[]>;
}

const ROW_RULES = new Set<Rule['type']>(['row_equals', 'row_compare', 'row_sum']);

function listOf(v: string | string[] | undefined): string[] {
  if (v === undefined || v === '*') return [];
  return Array.isArray(v) ? v : [v];
}

/** Boshqa shablonni kod bo'yicha topadi: e'lon qilingan → qoralama → arxiv (eng yuqori versiya) */
function templateByCode(templates: ReportTemplate[], code: string): ReportTemplate | undefined {
  const rank = { published: 0, draft: 1, archived: 2 } as const;
  return templates
    .filter((t) => t.code === code)
    .sort((a, b) => rank[a.status] - rank[b.status] || b.version - a.version)[0];
}

function walkCols(nodes: ColumnNode[], fn: (n: ColumnNode, path: string, parent: string, siblings: ColumnNode[]) => void, parent = '') {
  for (const n of nodes) {
    const path = parent ? `${parent}.${n.key}` : n.key;
    fn(n, path, parent, nodes);
    if (n.children?.length) walkCols(n.children, fn, path);
  }
}

function walkRows(nodes: RowNode[], fn: (n: RowNode) => void) {
  for (const n of nodes) {
    fn(n);
    if (n.children?.length) walkRows(n.children, fn);
  }
}

export function templatePrecheck(t: ReportTemplate, opts: PrecheckOptions = {}): PrecheckIssue[] {
  const out: PrecheckIssue[] = [];
  const seen = new Set<string>();
  const push = (i: PrecheckIssue) => {
    if (seen.has(i.key)) return;
    seen.add(i.key);
    out.push(i);
  };
  const model = buildModel(t);
  const own = t.code;

  /* ───── umumiy ───── */
  if (!t.appliesTo.length) {
    push({ key: 'appliesTo', level: 'error', message: "«Kimlar to'ldiradi» tanlanmagan — shakl hech bir tashkilotga yuborilmaydi", target: { tab: 'scoring' } });
  }
  if (!t.title.trim()) push({ key: 'title', level: 'error', message: "Shakl nomi bo'sh", target: { tab: 'scoring' } });
  if (!t.rows.length) push({ key: 'rows-empty', level: 'error', message: "Shaklda qatorlar yo'q", target: { tab: 'structure', kind: 'row' } });
  if (!t.columns.length) push({ key: 'cols-empty', level: 'error', message: "Shaklda ustunlar yo'q", target: { tab: 'structure', kind: 'col' } });

  /* ───── qatorlar ───── */
  const rowCount = new Map<string, number>();
  walkRows(t.rows, (n) => rowCount.set(n.code, (rowCount.get(n.code) ?? 0) + 1));
  walkRows(t.rows, (n) => {
    const target = { tab: 'structure' as const, kind: 'row' as const, id: n.code };
    if (!n.code.trim()) push({ key: `row-code-empty:${n.label}`, level: 'error', message: `Qator kodi bo'sh («${n.label || 'nomsiz'}»)`, target });
    else if ((rowCount.get(n.code) ?? 0) > 1) push({ key: `row-dup:${n.code}`, level: 'error', message: `Qator kodi takrorlangan: «${n.code}»`, target });
    if (!n.label.trim()) push({ key: `row-label:${n.code}`, level: 'error', message: `Qator ${n.code} nomi bo'sh`, target });
    if (n.mustEqualRow && !model.rowByCode.has(n.mustEqualRow)) {
      push({ key: `row-eq:${n.code}`, level: 'error', message: `Qator ${n.code}: «teng bo'lishi kerak» — ${n.mustEqualRow}-qator mavjud emas`, target });
    }
    if (n.computed) {
      const terms = parseRowFormula(n.computed);
      const missing = terms.map((x) => x.code).filter((c) => !model.rowByCode.has(c));
      if (!terms.length) push({ key: `row-f:${n.code}`, level: 'error', message: `Qator ${n.code} formulasi bo'sh yoki noto'g'ri`, target });
      else if (missing.length) push({ key: `row-f:${n.code}`, level: 'error', message: `Qator ${n.code} formulasida mavjud bo'lmagan qator: ${missing.join(', ')}`, target });
    }
  });

  /* ───── ustunlar ───── */
  const exists = (p: string) => model.columnByPath.has(p);
  walkCols(t.columns, (n, path, parent, siblings) => {
    const target = { tab: 'structure' as const, kind: 'col' as const, id: path };
    if (!n.key.trim()) push({ key: `col-key-empty:${parent}:${n.label}`, level: 'error', message: `Ustun kaliti bo'sh («${n.label || 'nomsiz'}»)`, target });
    else if (siblings.filter((s) => s.key === n.key).length > 1) push({ key: `col-dup:${path}`, level: 'error', message: `Ustun kaliti takrorlangan: «${path}»`, target });
    if (!n.label.trim()) push({ key: `col-label:${path}`, level: 'error', message: `Ustun ${path} nomi bo'sh`, target });
    if (n.computed && !n.children?.length) {
      try {
        const unknown = exprIdentifiers(n.computed).filter((id) => resolveColumnIdent(id, parent, exists) === null);
        if (unknown.length) push({ key: `col-f:${path}`, level: 'error', message: `Ustun ${path} formulasida mavjud bo'lmagan ustun: ${unknown.join(', ')}`, target });
      } catch (e) {
        push({ key: `col-f:${path}`, level: 'error', message: `Ustun ${path} formulasi xato: ${(e as Error).message}`, target });
      }
    }
  });

  /* ───── yopiq kataklar ───── */
  for (const c of t.disabledCells ?? []) {
    const i = c.indexOf('/');
    const row = c.slice(0, i);
    const col = c.slice(i + 1);
    if (!model.rowByCode.has(row) || !model.columnByPath.has(col)) {
      push({ key: `disabled:${c}`, level: 'warning', message: `Yopiq katak ${c} endi mavjud emas (qator yoki ustun o'chirilgan)`, target: { tab: 'structure' } });
    }
  }

  /* ───── qo'lda yozilgan qoidalar ───── */
  const idCount = new Map<string, number>();
  for (const r of t.rules) idCount.set(r.id, (idCount.get(r.id) ?? 0) + 1);
  for (const r of t.rules) {
    // o'chirilgan (yoqilmagan) qoida ishlamaydi — muammo faqat ogohlantirish
    const level: PrecheckLevel = r.enabled === false ? 'warning' : 'error';
    const add = (suffix: string, message: string, lvl: PrecheckLevel = level) => push({ key: `rule:${r.id}:${suffix}`, level: lvl, message: `${r.id}: ${message}`, target: { tab: 'rules', ruleId: r.id }, ruleId: r.id });
    if ((idCount.get(r.id) ?? 0) > 1) add('dup', 'qoida identifikatori takrorlangan', 'error');
    if (!r.message.trim()) add('msg', "AKM ko'radigan xabar bo'sh", 'warning');
    for (const p of ruleProblems(r, model, own, opts.templates ?? [])) add(p, p);
  }

  /* ───── qoidalarni sinov qiymatlarida ishga tushirish (dvigatel xatolari) ───── */
  if (opts.settings && t.rows.length && t.columns.length) {
    try {
      const related = (opts.templates ?? [])
        .filter((x) => x.code !== own && x.status !== 'archived')
        .map((x) => ({ template: x, values: {} as ValueGrid }));
      const { ruleErrors } = validate({ current: { template: t, values: opts.values ?? {}, dynamicRows: opts.dynamicRows }, related, settings: opts.settings });
      for (const e of ruleErrors) {
        const manual = t.rules.find((r) => r.id === e.ruleId);
        push({
          key: `rule:${e.ruleId}:run`,
          level: manual?.enabled === false ? 'warning' : 'error',
          message: `${e.ruleId}: qoida bajarilmadi — ${e.message}`,
          target: manual ? { tab: 'rules', ruleId: e.ruleId } : { tab: 'structure' },
          ruleId: e.ruleId,
        });
      }
    } catch (e) {
      push({ key: 'engine', level: 'error', message: `Tekshiruv dvigateli shablonni o'qiy olmadi: ${(e as Error).message}`, target: { tab: 'structure' } });
    }
  }

  return out;
}

/** Bitta qo'lda yozilgan qoidaning havola muammolari (o'qiladigan matnlar) */
function ruleProblems(r: Rule, model: TemplateModel, own: string, templates: ReportTemplate[]): string[] {
  const out: string[] = [];
  const hasRow = (c: string) => model.rowByCode.has(c);
  const hasCol = (p: string) => model.columnByPath.has(p);
  const need = (v: unknown, label: string) => {
    if (v === undefined || v === null || v === '' || (Array.isArray(v) && !v.length)) {
      out.push(`${label} ko'rsatilmagan`);
      return false;
    }
    return true;
  };
  const rowRef = (c: string | undefined, label: string) => {
    if (need(c, label) && !hasRow(c!)) out.push(`${label}: ${c}-qator mavjud emas`);
  };
  const colPattern = (p: string, label: string) => {
    if (p !== '*' && !expandColumnPattern(model, p).length) out.push(`${label}: «${p}» ustuni mavjud emas`);
  };
  const rowsList = (v: Rule['rows'], label = 'Qatorlar') => {
    const missing = listOf(v).filter((c) => !hasRow(c));
    if (missing.length) out.push(`${label}: ${missing.join(', ')} mavjud emas`);
  };
  const colsList = (v: Rule['columns'], label = 'Ustunlar') => {
    for (const p of listOf(v)) colPattern(p, label);
  };
  /** ustun operandi: ustun yo'li yoki ifoda */
  const colOperand = (expr: string | undefined, label: string) => {
    if (!need(expr, label)) return;
    if (hasCol(expr!)) return;
    try {
      const unknown = exprIdentifiers(expr!).filter((id) => resolveColumnIdent(id, '', hasCol) === null);
      if (unknown.length) out.push(`${label}: mavjud bo'lmagan ustun ${unknown.join(', ')}`);
    } catch (e) {
      out.push(`${label}: formula xato — ${(e as Error).message}`);
    }
  };
  /** "J1:3/kitob" katak manzili (boshqa shablon ham) */
  const cellRef = (ref: string | undefined, label: string) => {
    if (!need(ref, label)) return;
    const p = parseRef(ref!, own);
    let m: TemplateModel = model;
    if (p.template && p.template !== own) {
      const other = templateByCode(templates, p.template);
      if (!other) {
        out.push(`${label}: «${p.template}» shabloni topilmadi`);
        return;
      }
      m = buildModel(other);
    }
    if (!p.col) {
      out.push(`${label}: ustun ko'rsatilmagan (${ref})`);
      return;
    }
    if (!m.rowByCode.has(p.row)) out.push(`${label}: ${p.template ?? own}:${p.row}-qator mavjud emas`);
    if (!m.columnByPath.has(p.col)) out.push(`${label}: ${p.template ?? own} «${p.col}» ustuni mavjud emas`);
  };

  switch (r.type) {
    case 'row_equals':
    case 'row_compare':
      rowRef(r.left, 'Chap qator');
      rowRef(r.right, "O'ng qator");
      colsList(r.columns);
      break;
    case 'row_sum':
      rowRef(r.target, 'Jami qator');
      if (need(r.of, "Qo'shiluvchi qatorlar")) rowsList(r.of, "Qo'shiluvchi qatorlar");
      colsList(r.columns);
      break;
    case 'col_equals':
    case 'col_compare':
      colOperand(r.left, 'Chap ustun');
      colOperand(r.right, "O'ng ustun");
      rowsList(r.rows);
      break;
    case 'col_sum':
      if (need(r.target, 'Jami ustun') && !hasCol(r.target!)) out.push(`Jami ustun: «${r.target}» mavjud emas`);
      if (need(r.of, "Qo'shiluvchi ustunlar")) for (const p of r.of!) colPattern(p, "Qo'shiluvchi ustunlar");
      rowsList(r.rows);
      break;
    case 'cross_table':
      cellRef(r.left, 'Chap katak');
      cellRef(r.right, "O'ng katak");
      break;
    case 'period_change':
    case 'period_unchanged': {
      if (!need(r.cell, 'Katak')) break;
      const p = parseRef(r.cell!, own);
      if (p.template && p.template !== own) out.push(`Katak: davr qoidasi faqat o'z shakliga (${own}) tegishli bo'lishi mumkin`);
      else {
        if (p.row !== '*' && !hasRow(p.row)) out.push(`Katak: ${p.row}-qator mavjud emas`);
        if (p.col) colPattern(p.col, 'Katak');
      }
      break;
    }
    case 'conditional_required':
      colOperand(r.if, 'Shart');
      if (need(r.then, 'Majburiy ustun')) {
        const missing = r.then!.split('|').map((s) => s.trim()).filter((c) => !hasCol(c));
        if (missing.length) out.push(`Majburiy ustun: ${missing.join(', ')} mavjud emas`);
      }
      rowsList(r.rows);
      break;
    case 'pair_compare':
    case 'value_type':
    case 'format':
    case 'period_cumulative':
      rowsList(r.rows);
      colsList(r.columns);
      break;
    default:
      if (ROW_RULES.has(r.type)) colsList(r.columns);
  }
  return out;
}

export function precheckErrors(issues: PrecheckIssue[]): PrecheckIssue[] {
  return issues.filter((i) => i.level === 'error');
}

/** Qoida → muammolar (RulesTab'dagi «Buzuq» belgisi uchun) */
export function issuesByRule(issues: PrecheckIssue[]): Map<string, PrecheckIssue[]> {
  const m = new Map<string, PrecheckIssue[]>();
  for (const i of issues) {
    if (!i.ruleId) continue;
    m.set(i.ruleId, [...(m.get(i.ruleId) ?? []), i]);
  }
  return m;
}

/**
 * Tuzilma o'zgarishi (masalan qator o'chirish) natijasida yangi paydo bo'ladigan muammolar:
 * `after` dagi, `before` da bo'lmagan muammolar. O'chirishni tasdiqlash oynasida ishlatiladi.
 */
export function newIssues(before: PrecheckIssue[], after: PrecheckIssue[]): PrecheckIssue[] {
  const keys = new Set(before.map((i) => i.key));
  return after.filter((i) => !keys.has(i.key));
}
