// seed/report-templates.json — yagona manba. Shakllar qo'lda qayta yozilmaydi, shu yerda import qilinadi.

import type {
  CellComment,
  CellValue,
  ColumnNode,
  PeriodKey,
  ReportTemplate,
  RowNode,
  Rule,
  ScoringSettings,
  ValueGrid,
} from '@/types';
import seedJson from '@/seed/report-templates.json';

/* ───────────── seed fayli tuzilmasi ───────────── */

interface SeedSample {
  org: string;
  period: string;
  values?: Record<string, Record<string, CellValue>>;
  sections?: { title: string; items: SeedPlanItem[] }[];
  sampleNote?: string;
}

export interface SeedPlanItem {
  no: string;
  name: string;
  unit: string;
  plan: number | string | null;
  fact: number | string | null;
  deadline: string;
  mechanism: string;
}

interface SeedTemplate {
  code: string;
  title: string;
  kind: ReportTemplate['kind'];
  periodicity: ReportTemplate['periodicity'];
  unit?: string;
  columns: ColumnNode[];
  rows?: RowNode[];
  rules: Rule[];
  /** "qator/ustun.yo'li" — kiritilmaydigan kataklar (masalan J7 internet ustunlari faqat 1.1-qatorda) */
  disabledCells?: string[];
  sample: SeedSample;
  sampleQuarter?: SeedSample;
  note?: string;
  sections?: string[];
}

interface SeedFile {
  meta: { source: string; missingTemplates: string[]; cellRefSyntax: string };
  scoring: Omit<ScoringSettings, 'updatedAt'>;
  orgHierarchy: {
    regions: string[];
    counts: { viloyat_akm: number; tuman_akm: number; total_monitoring_objects: number };
    sampleRegion: { name: string; regionalAkm: string; districtAkms: string[]; aggregationNote: string };
  };
  templates: SeedTemplate[];
}

export const seed = seedJson as unknown as SeedFile;

const SEED_DATE = '2026-01-10T09:00:00+05:00';

/* ───────────── ball sozlamalari ───────────── */

export function seedScoringSettings(): ScoringSettings {
  return structuredClone({ ...seed.scoring, updatedAt: SEED_DATE }) as ScoringSettings;
}

/* ───────────── shablonlar ───────────── */

export function templateId(code: string, version = 1) {
  return `tpl-${code.toLowerCase()}-v${version}`;
}

function planFactRows(sections: string[]): RowNode[] {
  const roman = ['I', 'II', 'III', 'IV', 'V', 'VI', 'VII', 'VIII', 'IX', 'X'];
  return sections.map((title, i) => ({
    code: roman[i] ?? `S${i + 1}`,
    label: title.replace(/^[IVX]+\.\s*/, ''),
    childrenRelation: 'none' as const,
    allowDynamicRows: true,
  }));
}

export function seedTemplates(): ReportTemplate[] {
  const weights = seed.scoring.templateWeights as Record<string, number>;
  const out: ReportTemplate[] = seed.templates.map((t) => {
    const columns = structuredClone(t.columns);
    if (t.kind === 'plan_fact') {
      const pct = columns.find((c) => c.key === 'pct');
      if (pct) Object.assign(pct, { decimals: 1, unit: '%' });
    }
    return {
      id: templateId(t.code),
      familyId: `fam-${t.code}`,
      code: t.code,
      title: t.title,
      kind: t.kind,
      periodicity: t.periodicity,
      version: 1,
      status: 'published',
      unit: t.unit,
      columns,
      rows: t.kind === 'plan_fact' ? planFactRows(t.sections ?? []) : structuredClone(t.rows ?? []),
      rules: structuredClone(t.rules).map((r) => ({ ...r, enabled: true })),
      disabledCells: [...(t.disabledCells ?? [])],
      scoring: { maxScore: 100, weight: weights[t.code] ?? 10 },
      appliesTo: ['region', 'district'],
      sections: t.sections,
      note: t.note,
      createdAt: SEED_DATE,
      updatedAt: SEED_DATE,
      publishedAt: SEED_DATE,
    } satisfies ReportTemplate;
  });

  // meta.missingTemplates (hozir J8) — namunada yo'q, konstruktor namoyishi uchun bo'sh qoralama
  for (const code of seed.meta.missingTemplates) {
    out.push({
      id: templateId(code),
      familyId: `fam-${code}`,
      code,
      title: `Jadval-${code.slice(1)} (namunada yo'q)`,
      description: "Namunaviy Excel faylida bu jadval yo'q — konstruktorda yig'iladi",
      kind: 'matrix',
      periodicity: 'quarter',
      version: 1,
      status: 'draft',
      columns: [],
      rows: [],
      rules: [],
      disabledCells: [],
      scoring: { maxScore: 100, weight: 10 },
      appliesTo: ['region', 'district'],
      createdAt: SEED_DATE,
      updatedAt: SEED_DATE,
    });
  }
  const order = ['J1', 'J2', 'J3', 'J4', 'J5', 'J6', 'J7', 'J8', 'J9', 'J10', 'IR'];
  return out.sort((a, b) => order.indexOf(a.code) - order.indexOf(b.code));
}

/* ───────────── namunaviy qiymatlar (Nodirabegim AKM) ───────────── */

export interface SampleSubmission {
  code: string;
  period: PeriodKey;
  values: ValueGrid;
  dynamicRows?: Record<string, RowNode[]>;
  comments?: CellComment[];
  importNotes?: string[];
}

function normalizeCode(no: string): string {
  return no.trim().replace(/\.+$/, '');
}

function parseLegacyNumber(v: number | string | null): { value: number | null; original?: string } {
  if (v === null || v === undefined) return { value: null };
  if (typeof v === 'number') return { value: v };
  const m = v.match(/\d+(?:[.,]\d+)?/);
  return { value: m ? Number(m[0].replace(',', '.')) : null, original: v };
}

/**
 * Ish reja ijrosi (plan_fact) eski Excel ko'rinishidan import:
 *  • bo'limlar (I–VIII) qat'iy; tadbirlar — AKM qatorlari (dinamik);
 *  • "4.1" kabi raqamlar "4" ning bolasi sifatida joylashadi;
 *  • Excel'dagi takroriy qatorlar (bir xil raqam) birlashtiriladi;
 *  • bir katakda bir nechta son bo'lsa ("9000\n1000\n8000") — birinchisi olinadi,
 *    asl matn katak izohida saqlanadi.
 */
export function importPlanFact(
  template: ReportTemplate,
  sections: { title: string; items: SeedPlanItem[] }[],
): Omit<SampleSubmission, 'code' | 'period'> {
  const values: ValueGrid = {};
  const dynamicRows: Record<string, RowNode[]> = {};
  const comments: CellComment[] = [];
  const notes: string[] = [];
  const byCode = new Map<string, RowNode>();

  sections.forEach((sec, si) => {
    const sectionRow = template.rows[si];
    if (!sectionRow) return;
    const top: RowNode[] = [];
    for (const item of sec.items) {
      const code = normalizeCode(item.no);
      const plan = parseLegacyNumber(item.plan);
      const fact = parseLegacyNumber(item.fact);
      if (byCode.has(code)) {
        const existing = values[code];
        if (!existing.mechanism && item.mechanism) existing.mechanism = item.mechanism;
        notes.push(`"${code}" raqamli qator Excel'da takrorlangan — birlashtirildi`);
        continue;
      }
      const node: RowNode = { code, label: item.name.trim(), dynamic: true };
      byCode.set(code, node);
      // ota: eng uzun mos prefiks ("14.1" → "14")
      const parts = code.split('.');
      let parent: RowNode | undefined;
      for (let k = parts.length - 1; k > 0 && !parent; k--) parent = byCode.get(parts.slice(0, k).join('.'));
      if (parent && parent !== node) {
        (parent.children ??= []).push(node);
        parent.childrenRelation ??= 'none';
      } else top.push(node);

      values[code] = {
        name: item.name.trim(),
        unit: item.unit || null,
        plan: plan.value,
        fact: fact.value,
        deadline: item.deadline || null,
        mechanism: item.mechanism?.trim() ? item.mechanism.trim() : null,
      };
      for (const [col, parsed] of [
        ['plan', plan],
        ['fact', fact],
      ] as const) {
        if (parsed.original !== undefined) {
          comments.push({
            id: `imp-${code}-${col}`,
            cell: `${code}/${col}`,
            author: 'Excel import',
            authorRole: 'akm',
            kind: 'import',
            at: SEED_DATE,
            text: `Excel'da bir katakda bir nechta qiymat: "${parsed.original.replace(/\n+/g, ' / ')}". Birinchisi olindi — kerak bo'lsa qatorni bo'lib chiqing.`,
          });
        }
      }
    }
    dynamicRows[sectionRow.code] = top;
  });
  return { values, dynamicRows, comments, importNotes: notes };
}

export function seedSamples(templates: ReportTemplate[] = seedTemplates()): SampleSubmission[] {
  const out: SampleSubmission[] = [];
  for (const t of seed.templates) {
    const period = t.sample.period as PeriodKey;
    if (t.kind === 'plan_fact' && t.sample.sections) {
      const tpl = templates.find((x) => x.code === t.code)!;
      out.push({ code: t.code, period, ...importPlanFact(tpl, t.sample.sections) });
    } else if (t.sample.values) {
      out.push({ code: t.code, period, values: structuredClone(t.sample.values) });
    }
    if (t.sampleQuarter?.values) {
      out.push({ code: t.code, period: t.sampleQuarter.period as PeriodKey, values: structuredClone(t.sampleQuarter.values) });
    }
  }
  return out;
}

export const SAMPLE_ORG_KEY = 'nodirabegim';
