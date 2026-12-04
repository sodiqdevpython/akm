// Ball tizimi (7-bo'lim).
//
// Shablon bali = max(0, 100 − Σ_qoida min(qoida ayirmalari yig'indisi, perRuleCap)
//                         − min(bo'sh majburiy kataklar × 1, 10))
// E'lon bo'yicha AKM bali = Σ(shablon bali × vazn) / Σ vazn − kechikish − qaytarilganlik
// Sifat indeksi = 0.3 × to'liqlik% + 0.5 × muvofiqlik (ball) + 0.2 × o'z vaqtida%
// Bo'sh shakl (not_empty topilmasi) — 0 ball: ma'lumot yo'q joyda muvofiqlik ham yo'q.

import type { Finding, Justification, RuleDeduction, ScoreBreakdown, ScoringSettings, Severity } from '@/types';

export function round1(v: number): number {
  return Math.round(v * 10) / 10;
}

/**
 * Asoslash izohining topilmaga nisbatan holati:
 *  - 'stale' — izoh yozilgandan keyin topilmadagi qiymatlar o'zgargan (izoh endi bu qiymatni asoslamaydi)
 *  - aks holda izohning o'z holati (pending / accepted / rejected)
 * Muhrsiz eski yozuvlar (valueStamp yoki Finding.stamp yo'q) — amalda deb hisoblanadi.
 */
export type JustificationState = Justification['status'] | 'stale';

export function justificationState(j: Justification | undefined, f: Finding): JustificationState | null {
  if (!j) return null;
  if (j.status !== 'rejected' && j.valueStamp && f.stamp && j.valueStamp !== f.stamp) return 'stale';
  return j.status;
}

/** Ball qaytariladigan (qabul qilingan va eskirmagan) izohli topilmalar kalitlari */
function acceptedKeys(findings: Finding[], justifications: Justification[] = []): Set<string> {
  const byKey = new Map(justifications.map((j) => [j.findingKey, j]));
  return new Set(findings.filter((f) => justificationState(byKey.get(f.key), f) === 'accepted').map((f) => f.key));
}

export function templateScore(findings: Finding[], settings: ScoringSettings, justifications: Justification[] = []): ScoreBreakdown {
  const accepted = settings.justification.restoresPenaltyWhenAccepted ? acceptedKeys(findings, justifications) : new Set<string>();
  const byRule = new Map<string, RuleDeduction>();
  let emptyCount = 0;
  let blockers = 0;
  let emptyForm: Finding | null = null;

  for (const f of findings) {
    if (f.severity === 'block') blockers++;
    if (f.ruleType === 'not_empty') {
      if (f.severity !== 'info') emptyForm = f;
      continue;
    }
    if (f.ruleType === 'required') {
      // qoida "ma'lumot" darajasiga yoki 0 jarimaga o'zgartirilgan bo'lsa — to'liqlik savatiga tushmaydi
      if (f.severity !== 'info' && f.penalty > 0) emptyCount++;
      continue;
    }
    if (f.penalty <= 0) continue;
    let d = byRule.get(f.ruleId);
    if (!d) {
      d = { ruleId: f.ruleId, severity: f.severity, findings: 0, raw: 0, restored: 0, capped: 0, message: f.message };
      byRule.set(f.ruleId, d);
    }
    d.findings++;
    const justified = f.severity === 'warning' && accepted.has(f.key);
    if (justified) d.restored += f.penalty;
    else d.raw += f.penalty;
  }

  const deductions = [...byRule.values()].map((d) => ({ ...d, capped: Math.min(d.raw, settings.perRuleCap) }));
  const emptyPenalty = Math.min(emptyCount * settings.emptyRequiredCell.penalty, settings.emptyRequiredCell.cap);
  if (emptyForm) {
    // bo'sh shakl: butun boshlang'ich ball ayiriladi (qoida cheklovi qo'llanmaydi)
    deductions.push({ ruleId: emptyForm.ruleId, severity: emptyForm.severity, findings: 1, raw: settings.base, restored: 0, capped: settings.base, message: emptyForm.message });
  }
  const total = Math.max(0, settings.base - deductions.reduce((s, d) => s + d.capped, 0) - emptyPenalty);
  return {
    base: settings.base,
    deductions: deductions.sort((a, b) => b.capped - a.capped),
    emptyRequired: { count: emptyCount, penalty: emptyPenalty },
    blockers,
    total: round1(total),
  };
}

/** Bitta topilmaning ballga haqiqiy ta'siri (cheklovlar hisobga olingan) */
export interface FindingImpact {
  /** shu topilmaning nominal ayirmasi (bo'sh majburiy katak uchun — katak jarimasi) */
  penalty: number;
  /** izoh qabul qilingan — ayirma qaytarilgan */
  restored: boolean;
  /** qoida (yoki bo'sh majburiy kataklar) bo'yicha jami ayirma cheklovga yetgan */
  capped: boolean;
  /** qoida bo'yicha jami haqiqiy ayirma (cheklovdan keyin) */
  ruleTotal: number;
  /** qoida bo'yicha cheklov: perRuleCap yoki bo'sh majburiy kataklar cheklovi */
  cap: number;
}

export interface ScoreImpacts {
  score: ScoreBreakdown;
  byKey: Map<string, FindingImpact>;
  /** jiddiylik guruhlari bo'yicha haqiqiy ayirma — panel sarlavhalari ball bilan mos keladi */
  bySeverity: Record<Severity, number>;
}

/**
 * Topilmalar panelida ko'rsatish uchun: har bir topilma va jiddiylik guruhi bo'yicha ayirmalar
 * templateScore bilan bir xil hisoblanadi (qoida bo'yicha maks −perRuleCap, bo'sh kataklar — maks cap).
 */
export function scoreImpacts(findings: Finding[], settings: ScoringSettings, justifications: Justification[] = []): ScoreImpacts {
  const score = templateScore(findings, settings, justifications);
  const accepted = settings.justification.restoresPenaltyWhenAccepted ? acceptedKeys(findings, justifications) : new Set<string>();
  const dByRule = new Map(score.deductions.map((d) => [d.ruleId, d]));
  const bySeverity: Record<Severity, number> = { block: 0, error: 0, warning: 0, info: 0 };
  for (const d of score.deductions) bySeverity[d.severity] += d.capped;
  const byKey = new Map<string, FindingImpact>();
  const emptyCell = settings.emptyRequiredCell;
  let requiredSeverity: Severity | null = null;
  for (const f of findings) {
    if (f.ruleType === 'required') {
      const counts = f.severity !== 'info' && f.penalty > 0;
      if (counts) requiredSeverity ??= f.severity;
      byKey.set(f.key, {
        penalty: counts ? emptyCell.penalty : 0,
        restored: false,
        capped: score.emptyRequired.count * emptyCell.penalty > score.emptyRequired.penalty,
        ruleTotal: score.emptyRequired.penalty,
        cap: emptyCell.cap,
      });
      continue;
    }
    const d = dByRule.get(f.ruleId);
    if (f.ruleType === 'not_empty') {
      byKey.set(f.key, { penalty: d?.capped ?? 0, restored: false, capped: false, ruleTotal: d?.capped ?? 0, cap: settings.base });
      continue;
    }
    byKey.set(f.key, {
      penalty: Math.max(0, f.penalty),
      restored: f.severity === 'warning' && accepted.has(f.key),
      capped: Boolean(d && d.raw > d.capped),
      ruleTotal: d?.capped ?? 0,
      cap: settings.perRuleCap,
    });
  }
  if (requiredSeverity) bySeverity[requiredSeverity] += score.emptyRequired.penalty;
  return { score, byKey, bySeverity };
}

export interface WeightedPart {
  code: string;
  score: number;
  weight?: number;
}

export interface CampaignScore {
  weighted: number;
  latePenalty: number;
  returnPenalty: number;
  total: number;
  parts: { code: string; score: number; weight: number }[];
}

export function weightedScore(parts: WeightedPart[], settings: ScoringSettings): number {
  let sw = 0;
  let s = 0;
  for (const p of parts) {
    const w = p.weight ?? settings.templateWeights[p.code] ?? 10;
    sw += w;
    s += p.score * w;
  }
  return sw ? round1(s / sw) : 0;
}

export function campaignScore(
  parts: WeightedPart[],
  opts: { lateDays?: number; returnCount?: number },
  settings: ScoringSettings,
  latePolicy = settings.late,
): CampaignScore {
  const weighted = weightedScore(parts, settings);
  const lateDays = Math.max(0, (opts.lateDays ?? 0) - latePolicy.graceDays);
  const latePenalty = Math.min(lateDays * latePolicy.perDay, latePolicy.cap);
  const returnPenalty = (opts.returnCount ?? 0) * settings.returnedForRevision.penalty;
  return {
    weighted,
    latePenalty,
    returnPenalty,
    total: round1(Math.max(0, weighted - latePenalty - returnPenalty)),
    parts: parts.map((p) => ({ code: p.code, score: p.score, weight: p.weight ?? settings.templateWeights[p.code] ?? 10 })),
  };
}

const TASHKENT_OFFSET_MS = 5 * 60 * 60 * 1000;
/** Asia/Tashkent (UTC+5, yozgi vaqt yo'q) kalendar sanasi — brauzer vaqt zonasidan qat'i nazar */
function tashkentDay(d: Date): number {
  return Math.floor((d.getTime() + TASHKENT_OFFSET_MS) / 86_400_000);
}

/** Kechikish kunlari (Asia/Tashkent kalendar kunlari) */
export function lateDays(submittedAt: string | undefined, deadline: string): number {
  if (!submittedAt) return 0;
  const s = new Date(submittedAt);
  const d = new Date(deadline);
  if (s <= d) return 0;
  return Math.max(1, tashkentDay(s) - tashkentDay(d));
}

export function qualityIndex(
  v: { completeness: number; consistency: number; timeliness: number },
  settings: ScoringSettings,
): number {
  const w = settings.qualityIndex;
  return round1(w.completeness * v.completeness + w.consistency * v.consistency + w.timeliness * v.timeliness);
}

export type ScoreTone = 'good' | 'mid' | 'bad';

/** ≥90 yashil, 70–89 sariq, <70 qizil */
export function scoreTone(score: number | null | undefined): ScoreTone {
  if (score === null || score === undefined) return 'mid';
  if (score >= 90) return 'good';
  if (score >= 70) return 'mid';
  return 'bad';
}
