/**
 * «Oldingi hisobotdan to'ldirish»: shu tashkilotning shu turdagi (shakl kodi bir xil) boshqa e'londagi
 * eng oxirgi yuborilgan hisoboti qiymatlari. Hech narsa yozilmaydi — qiymatlarni tahrirlovchi o'ziga oladi,
 * foydalanuvchi tekshirib chiqadi, avtosaqlash saqlaydi (bekor qilish — «Ortga»).
 *
 * DRF rejimida — `GET /api/submissions/{id}/prefill-source`; lokal (demo) rejimda — brauzer omboridan.
 */

import type { ReportTemplate, RowNode, ValueGrid } from '@/types';
import { cellKind, cellValueType, getModel } from '@/lib/validation';
import { getSource, dbStore } from './dbStore';
import * as drf from './drf';

export interface PrefillSource {
  /** `report` — oldingi hisobot; `organization` — tashkilotga biriktirilgan ma'lumot («Bino», backend docs/org-building-spec.md) */
  kind?: 'report' | 'organization';
  /** bog'langan shakl: bo'sh hisobot ochilganda o'zi to'ldiriladi */
  auto?: boolean;
  /** tashkilot ma'lumoti manbasi: savolnoma fayli yoki «Hisobot yuborish» nomi */
  note?: string;
  submissionId: string | null;
  campaignTitle: string;
  period: string;
  submittedAt: string;
  values: ValueGrid;
  dynamicRows: Record<string, RowNode[]>;
}

const SENT = new Set(['submitted', 'in_review', 'accepted', 'returned']);

function localSource(subId: string): PrefillSource | null {
  const src = getSource();
  const sub = src.submission(subId);
  const code = sub && src.template(sub.templateId)?.code;
  if (!sub || !code) return null;
  const candidates = Object.values(dbStore.getState().submissions)
    .filter((s) => s.orgId === sub.orgId && s.campaignId !== sub.campaignId && (s.versions.length > 0 || SENT.has(s.status)))
    .filter((s) => src.template(s.templateId)?.code === code)
    .map((s) => ({ s, at: s.versions.at(-1)?.at ?? s.submittedAt ?? '' }))
    .filter((x) => x.at)
    .sort((a, b) => b.at.localeCompare(a.at));
  const best = candidates[0];
  if (!best) return null;
  const m = src.materialize(best.s);
  const last = best.s.versions.at(-1);
  const campaign = src.campaign(best.s.campaignId);
  return {
    submissionId: best.s.id,
    campaignTitle: campaign?.title ?? '',
    period: campaign?.period ?? '',
    submittedAt: best.at,
    values: structuredClone(last?.values ?? m.values),
    dynamicRows: structuredClone(m.dynamicRows ?? {}),
  };
}

export async function fetchPrefillSource(subId: string): Promise<PrefillSource | null> {
  if (drf.DRF_ENABLED) return (await drf.fetchPrefillSource(subId)) as PrefillSource | null;
  return localSource(subId);
}

export interface PrefillPlan {
  dynamicRows: Record<string, RowNode[]>;
  values: ValueGrid;
  /** to'ldiriladigan kataklar soni */
  cells: number;
  /** ulardan hozir qiymati bor (almashtiriladigan) kataklar */
  overwrite: number;
}

/**
 * Oldingi hisobot qiymatlari joriy shaklning faqat KIRITILADIGAN kataklariga (hisoblanadigan, fayl — yo'q).
 * Dinamik qatorlar: AKM shu ota qatorga hali qator qo'shmagan bo'lsa — oldingi hisobotdagilari olinadi.
 * Kirishlar o'zgartirilmaydi — yangi qiymatlar jadvali qaytadi.
 */
export function buildPrefill(
  template: ReportTemplate,
  working: { values: ValueGrid; dynamicRows?: Record<string, RowNode[]> },
  source: PrefillSource,
): PrefillPlan {
  const dynamicRows: Record<string, RowNode[]> = structuredClone(working.dynamicRows ?? {});
  for (const [parent, rows] of Object.entries(source.dynamicRows ?? {}))
    if (!dynamicRows[parent]?.length && rows.length) dynamicRows[parent] = structuredClone(rows);
  const model = getModel(template, dynamicRows);
  const values: ValueGrid = structuredClone(working.values);
  let cells = 0;
  let overwrite = 0;
  for (const [row, cols] of Object.entries(source.values ?? {})) {
    for (const [col, value] of Object.entries(cols ?? {})) {
      if (value === null || value === undefined || value === '') continue;
      if (cellKind(model, row, col) !== 'input' || cellValueType(model, row, col) === 'file') continue;
      const cur = values[row]?.[col];
      if (cur === value) continue;
      if (cur !== null && cur !== undefined && cur !== '') overwrite++;
      (values[row] ??= {})[col] = value;
      cells++;
    }
  }
  return { dynamicRows, values, cells, overwrite };
}
