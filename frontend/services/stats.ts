// Statistika servisi: qabul qilingan hisobotlardan tashkiliy yig'indilar (drill-down uchun).

import type { Campaign, Organization, PeriodKey, ReportTemplate, ValueGrid } from '@/types';
import { aggregateGrids, type AggregateResult } from '@/lib/aggregation';
import { getModel, prepareShared } from '@/lib/validation/engine';
import type { EvalSource } from './evaluation';
import type { SubmissionRecord } from './mock/world';

const ACCEPTED = new Set(['accepted']);

const gridCache = new Map<string, ValueGrid>();

/** Hosila qiymatlar keshini tozalash (mijoz: dunyo qayta qurilganda — oldingi foydalanuvchi qiymatlari qolmasin) */
export function clearStatsCache() {
  gridCache.clear();
}

/** Hisobotning samarali (hisoblangan ustun/qatorlar bilan) qiymatlari */
export function resolvedValues(src: EvalSource, sub: SubmissionRecord, template: ReportTemplate): ValueGrid {
  const key = `${sub.id}@${sub.updatedAt}@${template.updatedAt}`;
  const hit = gridCache.get(key);
  if (hit) return hit;
  const m = src.materialize(sub);
  const v = prepareShared({ template, values: m.values, dynamicRows: m.dynamicRows }).grid.values;
  // ~11 ming hisobot (barcha davrlar) sig'adi — kichik chegara analitikada qayta-qayta tozalanib, gridlar qayta hisoblanardi
  if (gridCache.size > 30_000) gridCache.clear();
  gridCache.set(key, v);
  return v;
}

export interface AggregateOptions {
  acceptedOnly?: boolean;
}

/** Bir e'londagi shakl bo'yicha tashkilotlar yig'indisi */
export function aggregate(src: EvalSource & { indexes: { byCampaign: Map<string, string[]> } }, campaign: Campaign, templateCode: string, orgIds: string[], opts: AggregateOptions = {}): AggregateResult & { template: ReportTemplate | null } {
  const acceptedOnly = opts.acceptedOnly ?? true;
  const ids = new Set(orgIds);
  const subs = (src.indexes.byCampaign.get(campaign.id) ?? []).map((id) => src.submission(id)!).filter((s) => ids.has(s.orgId) && src.template(s.templateId)?.code === templateCode);
  const template = subs[0] ? src.template(subs[0].templateId)! : null;
  if (!template) return { values: {}, included: [], missing: orgIds, template: null };
  const inc = subs.filter((s) => (acceptedOnly ? ACCEPTED.has(s.status) : !['not_started', 'missed'].includes(s.status)));
  const model = getModel(template, inc[0] ? src.materialize(inc[0]).dynamicRows : undefined);
  const values = aggregateGrids(
    model,
    inc.map((s) => resolvedValues(src, s, template)),
  );
  const incIds = new Set(inc.map((s) => s.orgId));
  return { values, included: [...incIds], missing: orgIds.filter((id) => !incIds.has(id)), template };
}

/** Bitta katak qiymati tashkilotlar kesimida (drill-down) */
export function cellByOrg(src: EvalSource & { indexes: { byCampaign: Map<string, string[]> } }, campaign: Campaign, templateCode: string, row: string, col: string, orgs: Organization[], acceptedOnly = true) {
  const ids = new Map(orgs.map((o) => [o.id, o]));
  const out: { org: Organization; value: number | null; status: SubmissionRecord['status'] }[] = [];
  for (const id of src.indexes.byCampaign.get(campaign.id) ?? []) {
    const s = src.submission(id)!;
    const o = ids.get(s.orgId);
    if (!o) continue;
    const t = src.template(s.templateId);
    if (t?.code !== templateCode) continue;
    const ok = acceptedOnly ? s.status === 'accepted' : !['not_started', 'missed'].includes(s.status);
    const v = ok ? resolvedValues(src, s, t)[row]?.[col] : null;
    out.push({ org: o, value: typeof v === 'number' ? v : null, status: s.status });
  }
  return out;
}

/** Davr → e'lon. Qoralama hech qachon e'lon qilingan/yopilgan e'lonni bosib ketmaydi (faqat yagona bo'lsa ko'rinadi). */
export function campaignsByPeriod(campaigns: Campaign[]): Map<PeriodKey, Campaign> {
  const m = new Map<PeriodKey, Campaign>();
  const sorted = [...campaigns].sort((a, b) => Number(a.status !== 'draft') - Number(b.status !== 'draft') || a.opensAt.localeCompare(b.opensAt));
  for (const c of sorted) m.set(c.period, c);
  return m;
}
