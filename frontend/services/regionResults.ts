// Hudud bo'yicha e'lon natijalari (reyting, o'rtacha ball) — qiymatlarsiz xulosa. Server rejimida AKM brauzeri boshqa
// tashkilotlar hisobotlarini olmaydi, shuning uchun "Hududdagi o'rin" va "Hudud o'rtachasi" serverda shu funksiya bilan
// hisoblanadi (GET /api/akm/results). Hisob UI'dagi (lokal rejim) bilan bir xil: hududdagi faol tashkilotlar (milliy
// kutubxonasiz), balli natijalar ball bo'yicha kamayish tartibida, teng ballda — tashkilotlar tartibi.

import type { Organization, SubmissionStatus } from '@/types';
import { orgCampaignResult, type EvalSource } from './evaluation';

export interface RegionOrgResult {
  orgId: string;
  name: string;
  shortName: string;
  level: Organization['level'];
  /** e'lon bali (jarimalar bilan) yoki null — hali baholanmagan */
  score: number | null;
  /** to'ldirilganlik (0..1) */
  completeness: number;
  /** o'z vaqtida yuborilgan shakllar ulushi (0..1) yoki null — hali yuborilmagan */
  onTimeShare: number | null;
  submitted: number;
  total: number;
  statusCounts: Partial<Record<SubmissionStatus, number>>;
  /** hududdagi o'rin (1 — eng yuqori) yoki null — ball yo'q */
  rank: number | null;
}

export interface RegionCampaignResults {
  campaignId: string;
  regionId: string;
  orgs: RegionOrgResult[];
  /** balli tashkilotlar soni (o'rin "N/ranked") */
  ranked: number;
  /** balli tashkilotlar o'rtacha bali */
  avg: number | null;
}

/** Hudud reytingiga kiradigan tashkilotlar (UI'dagi bilan bir xil tartib) */
export function regionOrgIds(orgs: Record<string, Organization> | Organization[], regionId: string): string[] {
  const list = Array.isArray(orgs) ? orgs : Object.values(orgs);
  return list.filter((o) => o.regionId === regionId && o.level !== 'national' && o.status === 'active').map((o) => o.id);
}

export function regionCampaignResults(src: EvalSource, orgs: Record<string, Organization>, campaignId: string, regionId: string): RegionCampaignResults | null {
  const campaign = src.campaign(campaignId);
  if (!campaign || campaign.status === 'draft') return null;
  const rows: RegionOrgResult[] = [];
  for (const id of regionOrgIds(orgs, regionId)) {
    const r = orgCampaignResult(src, campaignId, id);
    if (!r) continue;
    const o = orgs[id];
    const statusCounts: Partial<Record<SubmissionStatus, number>> = {};
    for (const p of r.parts) statusCounts[p.status] = (statusCounts[p.status] ?? 0) + 1;
    rows.push({
      orgId: id,
      name: o.name,
      shortName: o.shortName,
      level: o.level,
      score: r.score ? r.score.total : null,
      completeness: Math.round(r.completeness * 1000) / 1000,
      onTimeShare: r.submitted ? Math.round((r.onTime / r.submitted) * 1000) / 1000 : null,
      submitted: r.submitted,
      total: r.total,
      statusCounts,
      rank: null,
    });
  }
  // Array.prototype.sort barqaror — teng ballda tashkilotlar tartibi saqlanadi (UI bilan bir xil)
  const scored = rows.filter((x) => x.score !== null).sort((a, b) => b.score! - a.score!);
  scored.forEach((x, i) => (x.rank = i + 1));
  const avg = scored.length ? scored.reduce((a, x) => a + x.score!, 0) / scored.length : null;
  return { campaignId, regionId, orgs: rows, ranked: scored.length, avg };
}

/** Tashkilotning o'rni ({pos, of}) yoki null */
export function rankOf(r: RegionCampaignResults | null | undefined, orgId: string | null | undefined): { pos: number; of: number } | null {
  const x = r && orgId ? r.orgs.find((o) => o.orgId === orgId) : undefined;
  return x?.rank ? { pos: x.rank, of: r!.ranked } : null;
}
