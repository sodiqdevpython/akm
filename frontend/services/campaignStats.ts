// E'lon bo'yicha umumiy ko'rsatkichlar (Boshqaruvchi / Rahbar panellari uchun).

import type { Campaign, Organization, Region } from '@/types';
import { evaluate, type EvalSource, type OrgCampaignResult } from './evaluation';
import type { SubmissionRecord } from './mock/world';

const SENT = new Set(['submitted', 'in_review', 'accepted']);

export function orgStatus(r: OrgCampaignResult | undefined): 'accepted' | 'in_review' | 'returned' | 'draft' | 'not_started' | 'missed' {
  if (!r) return 'not_started';
  const st = r.parts.map((p) => p.status);
  if (st.every((s) => s === 'not_started')) return 'not_started';
  if (st.some((s) => s === 'missed')) return 'missed';
  if (st.includes('returned')) return 'returned';
  if (st.some((s) => s === 'draft' || s === 'not_started')) return 'draft';
  if (st.some((s) => s === 'submitted' || s === 'in_review')) return 'in_review';
  return 'accepted';
}

/** Tashkilot barcha shakllarini yuborganmi (yuborilgan / ko'rib chiqilmoqda / qabul qilingan) */
export function isFullySent(r: OrgCampaignResult | undefined): boolean {
  return Boolean(r && r.parts.length && r.parts.every((p) => SENT.has(p.status)));
}

/** Hali to'liq yubormagan tashkilotlar — "To'liq yuborgan" KPI bilan bir xil ta'rif (qaytarilganlar ham kiradi) */
export function laggingOrgs(results: Map<string, OrgCampaignResult>): OrgCampaignResult[] {
  return [...results.values()].filter((r) => !isFullySent(r));
}

export function campaignSummary(results: Map<string, OrgCampaignResult>, subs: SubmissionRecord[]) {
  const all = [...results.values()];
  const fullySent = all.filter(isFullySent).length;
  const scored = all.filter((r) => r.score);
  return {
    orgs: all.length,
    fullySent,
    awaitingReview: subs.filter((s) => s.status === 'submitted' || s.status === 'in_review').length,
    returned: subs.filter((s) => s.status === 'returned').length,
    missed: subs.filter((s) => s.status === 'missed').length,
    subsSent: subs.filter((s) => SENT.has(s.status)).length,
    subsTotal: subs.length,
    avgScore: scored.length ? scored.reduce((a, r) => a + r.score!.total, 0) / scored.length : null,
    onTimePct: subs.filter((s) => SENT.has(s.status)).length ? (subs.filter((s) => SENT.has(s.status) && !s.lateDays).length / subs.filter((s) => SENT.has(s.status)).length) * 100 : null,
  };
}

export function regionProgress(regions: Region[], orgs: Organization[], subs: SubmissionRecord[]) {
  const byOrg = new Map(orgs.map((o) => [o.id, o]));
  return regions
    .map((r) => {
      const list = subs.filter((s) => byOrg.get(s.orgId)?.regionId === r.id);
      const sent = list.filter((s) => SENT.has(s.status)).length;
      const accepted = list.filter((s) => s.status === 'accepted').length;
      return { region: r, total: list.length, sent, accepted, pct: list.length ? sent / list.length : 0 };
    })
    .sort((a, b) => b.pct - a.pct);
}

export interface RuleStat {
  ruleId: string;
  templateCode: string;
  message: string;
  severity: string;
  count: number;
  orgs: number;
}

/** Eng ko'p buziladigan qoidalar — shakldagi noaniqlikni ko'rsatadi */
export function topRules(src: EvalSource, subs: SubmissionRecord[], limit = 10): RuleStat[] {
  const m = new Map<string, RuleStat & { orgSet: Set<string> }>();
  for (const s of subs) {
    if (s.status === 'not_started' || s.status === 'missed') continue;
    const ev = evaluate(src, s.id);
    if (!ev) continue;
    for (const f of ev.findings) {
      if (f.severity === 'info') continue;
      const k = f.ruleId.replace(/-AUTO-(SUM|SUB|EQ)-.+$/, '-AUTO-$1');
      let r = m.get(k);
      if (!r) {
        r = { ruleId: k, templateCode: f.templateCode, message: f.message.split(':')[0], severity: f.severity, count: 0, orgs: 0, orgSet: new Set() };
        m.set(k, r);
      }
      r.count++;
      r.orgSet.add(s.orgId);
    }
  }
  return [...m.values()]
    .map((r) => ({ ...r, orgs: r.orgSet.size }))
    .sort((a, b) => b.orgs - a.orgs || b.count - a.count)
    .slice(0, limit)
    .map(({ orgSet, ...r }) => (void orgSet, r));
}

export function campaignSubs(src: EvalSource & { indexes: { byCampaign: Map<string, string[]> } }, campaign: Campaign | null): SubmissionRecord[] {
  if (!campaign) return [];
  return (src.indexes.byCampaign.get(campaign.id) ?? []).map((id) => src.submission(id)!).filter(Boolean);
}

/**
 * Ko'rib chiqish navbati — qaror kutayotgan (yuborilgan / ko'rib chiqilmoqda) hisobotlar, eng eskisi birinchi.
 * Kelgan hisobotlar sahifasidagi "Navbatda" bo'limi bilan bir xil tartib (yopilgan e'londagilar ham kiradi).
 */
export function reviewQueue(src: EvalSource & { indexes: { byCampaign: Map<string, string[]> } }, campaigns: Campaign[]): SubmissionRecord[] {
  return campaigns
    .filter((c) => c.status !== 'draft')
    .flatMap((c) => campaignSubs(src, c))
    .filter((s) => s.status === 'submitted' || s.status === 'in_review')
    .sort((a, b) => (a.submittedAt ?? '').localeCompare(b.submittedAt ?? '') || a.id.localeCompare(b.id));
}

/** Navbatdagi keyingi / oldingi hisobot (aylanma). Joriy hisobot navbatda bo'lmasa — birinchisi / oxirgisi. */
export function queueNeighbor(queue: SubmissionRecord[], currentId: string, dir: 1 | -1): SubmissionRecord | null {
  const rest = queue.filter((s) => s.id !== currentId);
  if (!rest.length) return null;
  const i = queue.findIndex((s) => s.id === currentId);
  if (i < 0) return dir === 1 ? rest[0] : rest[rest.length - 1];
  const n = queue.length;
  return queue[(i + dir + n) % n];
}
