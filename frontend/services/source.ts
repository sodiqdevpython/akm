// EvalSource — do'kon (yoki test uchun dunyo) holatidan baholash manbai.

import type { Campaign, Organization, PeriodKey, ReportTemplate, ScoringSettings, SubmissionStatus } from '@/types';
import type { EvalSource, MaterializedValues } from './evaluation';
import { periodValues, type GenOrg } from './mock/values';
import type { SubmissionRecord } from './mock/world';

export interface SourceState {
  templates: Record<string, ReportTemplate>;
  campaigns: Record<string, Campaign>;
  submissions: Record<string, SubmissionRecord>;
  orgs: Record<string, Organization>;
  genOrgs: Record<string, GenOrg>;
  settings: ScoringSettings;
}

export interface Indexes {
  byCampaignOrg: Map<string, string[]>;
  byOrgPeriodCode: Map<string, string>;
  byCampaign: Map<string, string[]>;
}

/** Hisobotda qanchalik "haqiqiy" ma'lumot bor — indekslarda ustunlik uchun */
const SUB_RANK: Record<SubmissionStatus, number> = { accepted: 5, submitted: 4, in_review: 4, returned: 3, draft: 2, missed: 1, not_started: 0 };

export function buildIndexes(state: SourceState): Indexes {
  const byCampaignOrg = new Map<string, string[]>();
  const byOrgPeriodCode = new Map<string, string>();
  const byCampaign = new Map<string, string[]>();
  // bir davr uchun bir nechta e'lon bo'lsa (eski ma'lumot) — haqiqiy ma'lumotli hisobot ustun turadi:
  // qoralama e'lon hech qachon, so'ng hisobot holati, so'ng eng so'nggi e'lon (o'sish tartibida — oxirgisi yutadi)
  const subs = Object.values(state.submissions).sort((a, b) => {
    const ca = state.campaigns[a.campaignId];
    const cb = state.campaigns[b.campaignId];
    return (
      Number(ca?.status !== 'draft') - Number(cb?.status !== 'draft') ||
      SUB_RANK[a.status] - SUB_RANK[b.status] ||
      (ca?.opensAt ?? '').localeCompare(cb?.opensAt ?? '')
    );
  });
  for (const s of subs) {
    const c = state.campaigns[s.campaignId];
    const t = state.templates[s.templateId];
    if (!c || !t) continue;
    const k = `${s.campaignId}|${s.orgId}`;
    (byCampaignOrg.get(k) ?? byCampaignOrg.set(k, []).get(k)!).push(s.id);
    (byCampaign.get(s.campaignId) ?? byCampaign.set(s.campaignId, []).get(s.campaignId)!).push(s.id);
    byOrgPeriodCode.set(`${s.orgId}|${c.period}|${t.code}`, s.id);
  }
  return { byCampaignOrg, byOrgPeriodCode, byCampaign };
}

/**
 * Generator qiymatlari keshi: yozuv obyekti o'zgarmas (har o'zgarishda yangi obyekt), shuning uchun kalit — yozuvning o'zi
 * (+ e'lon/shablon/tashkilot identifikatori). Avval har chaqiruvda periodValues() structuredClone qilardi — analitikada
 * bitta hisobot o'nlab marta materializatsiya qilinadi (baholash, qo'shni shakllar, yig'indilar, to'ldirilganlik).
 * Natija faqat o'qish uchun: tahrir qiluvchilar (useReportEditor) o'z nusxasini oladi.
 */
const genCache = new WeakMap<SubmissionRecord, { c: Campaign; t: ReportTemplate; o: GenOrg; m: MaterializedValues }>();

export function materialize(state: SourceState, sub: SubmissionRecord): MaterializedValues {
  if (!sub.gen) return { values: sub.values, dynamicRows: sub.dynamicRows, attachments: sub.attachments };
  const campaign = state.campaigns[sub.campaignId];
  const template = state.templates[sub.templateId];
  const org = state.genOrgs[sub.orgId];
  if (!campaign || !template || !org) return { values: {}, attachments: [] };
  const hit = genCache.get(sub);
  if (hit && hit.c === campaign && hit.t === template && hit.o === org) return hit.m;
  const pv = periodValues(template.code, org, campaign.period, sub.gen);
  const m: MaterializedValues = {
    values: pv.values,
    dynamicRows: pv.dynamicRows ?? sub.dynamicRows,
    attachments: [...(pv.attachments ?? []), ...sub.attachments],
  };
  genCache.set(sub, { c: campaign, t: template, o: org, m });
  return m;
}

export function createSource(state: SourceState, idx: Indexes = buildIndexes(state)): EvalSource & { indexes: Indexes; state: SourceState } {
  return {
    indexes: idx,
    state,
    template: (id) => state.templates[id],
    campaign: (id) => state.campaigns[id],
    submission: (id) => state.submissions[id],
    findByPeriod: (orgId, period: PeriodKey, code) => {
      const id = idx.byOrgPeriodCode.get(`${orgId}|${period}|${code}`);
      return id ? state.submissions[id] : undefined;
    },
    orgSubmissions: (campaignId, orgId) => (idx.byCampaignOrg.get(`${campaignId}|${orgId}`) ?? []).map((id) => state.submissions[id]),
    materialize: (sub) => materialize(state, sub),
    // ball sozlamalari e'lon qilingan paytda qotiriladi — keyingi o'zgarishlar faqat yangi e'lonlarga ta'sir qiladi
    settings: (campaign) => campaign?.scoringSnapshot ?? state.settings,
  };
}
