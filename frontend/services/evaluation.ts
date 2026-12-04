// Hisobotni baholash: tekshiruv dvigateliga kerakli kontekstni yig'adi
// (shu tashkilotning boshqa shakllari, oldingi davr, yig'ma davr choraklari) va natijani keshlaydi.
// Backend'ga o'tganda shu mantiq NestJS servisiga ko'chadi.

import type { Attachment, Campaign, Finding, PeriodKey, ReportTemplate, RowNode, ScoreBreakdown, ScoringSettings, ValueGrid } from '@/types';
import { getModel, prepare, validate, type TemplateInput, type ValidateInput } from '@/lib/validation/engine';
import { fillStats } from '@/lib/validation/fill';
import { campaignScore, templateScore, type CampaignScore } from '@/lib/scoring';
import { previousStockPeriod, subQuarters } from '@/lib/periods';
import type { SubmissionRecord } from './mock/world';
import { templateWeight } from './scoringConfig';
import { validationEnabled } from './validationSwitch';

export interface MaterializedValues {
  values: ValueGrid;
  dynamicRows?: Record<string, RowNode[]>;
  attachments: Attachment[];
}

export interface EvalSource {
  template(id: string): ReportTemplate | undefined;
  campaign(id: string): Campaign | undefined;
  submission(id: string): SubmissionRecord | undefined;
  /** shu tashkilotning shu davrdagi (istalgan e'londagi) hisoboti */
  findByPeriod(orgId: string, period: PeriodKey, templateCode: string): SubmissionRecord | undefined;
  orgSubmissions(campaignId: string, orgId: string): SubmissionRecord[];
  materialize(sub: SubmissionRecord): MaterializedValues;
  settings(campaign?: Campaign): ScoringSettings;
}

export interface Evaluation {
  findings: Finding[];
  score: ScoreBreakdown;
  input: TemplateInput;
}

const cache = new Map<string, Evaluation>();

function stamp(s: SubmissionRecord | undefined) {
  // holat ham kalitda: yopish/uzaytirish updatedAt'ni o'zgartirmasa ham qo'shni shakllar to'plami o'zgaradi
  return s ? `${s.id}@${s.updatedAt}#${s.status}:${s.justifications.map((j) => j.status[0]).join('')}` : '-';
}

/** Tashkilot uchun amaldagi muddat: e'lon muddati va unga tegishli barcha uzaytirishlarning eng kechi */
export function effectiveDeadline(c: Campaign, orgId: string): string {
  let d = c.deadline;
  for (const e of c.extensions) if ((e.orgId === orgId || e.orgId === null) && e.deadline > d) d = e.deadline;
  return d;
}

const LOCKED = ['submitted', 'in_review', 'accepted'];

/** E'lon bali uchun shakl bali — jarimasiz (qaytarilganlik e'lon darajasida bir marta ayriladi) */
function partScore(src: EvalSource, sub: SubmissionRecord, campaign: Campaign): number | null {
  if (sub.status === 'missed') return 0;
  if (sub.status === 'not_started') {
    // e'lon ochiq va muddat o'tmagan — hali boshlanmagan shakl baholanmaydi; muddatdan keyin 0
    const open = campaign.status === 'published' && Date.now() <= new Date(effectiveDeadline(campaign, sub.orgId)).getTime();
    return open ? null : 0;
  }
  if (sub.frozenScore !== undefined && LOCKED.includes(sub.status)) return sub.frozenScore;
  const ev = evaluate(src, sub.id);
  return ev ? ev.score.total : null;
}

export function inputFor(src: EvalSource, sub: SubmissionRecord, period: PeriodKey): TemplateInput | null {
  const template = src.template(sub.templateId);
  if (!template) return null;
  const m = src.materialize(sub);
  return { template, values: m.values, dynamicRows: m.dynamicRows, attachments: m.attachments, period };
}

interface Ctx {
  sub: SubmissionRecord;
  campaign: Campaign;
  template: ReportTemplate;
  siblings: SubmissionRecord[];
  prev: SubmissionRecord | undefined;
  subs: { p: PeriodKey; s: SubmissionRecord }[];
}

function contextOf(src: EvalSource, subId: string): Ctx | null {
  const sub = src.submission(subId);
  if (!sub) return null;
  const campaign = src.campaign(sub.campaignId);
  const template = src.template(sub.templateId);
  if (!campaign || !template) return null;
  const siblings = src.orgSubmissions(sub.campaignId, sub.orgId).filter((s) => s.id !== sub.id);
  const prev = src.findByPeriod(sub.orgId, previousStockPeriod(campaign.period), template.code);
  const subs = subQuarters(campaign.period)
    .map((p) => ({ p, s: src.findByPeriod(sub.orgId, p, template.code) }))
    .filter((x): x is { p: PeriodKey; s: SubmissionRecord } => Boolean(x.s && x.s.status !== 'missed' && x.s.status !== 'not_started'));
  return { sub, campaign, template, siblings, prev, subs };
}

/** Dvigatel kirishi: joriy qiymatlar + shu tashkilotning boshqa shakllari + oldingi davr + choraklar */
export function buildValidateInput(src: EvalSource, subId: string, overrideValues?: MaterializedValues): ValidateInput | null {
  const c = contextOf(src, subId);
  if (!c) return null;
  const m = overrideValues ?? src.materialize(c.sub);
  const current: TemplateInput = { template: c.template, values: m.values, dynamicRows: m.dynamicRows, attachments: m.attachments, period: c.campaign.period };
  return {
    current,
    previous: c.prev && c.prev.status !== 'missed' ? inputFor(src, c.prev, previousStockPeriod(c.campaign.period)) : null,
    subPeriods: c.subs.map((x) => inputFor(src, x.s, x.p)).filter((x): x is TemplateInput => Boolean(x)),
    related: c.siblings
      .filter((s) => s.status !== 'not_started' && s.status !== 'missed')
      .map((s) => inputFor(src, s, c.campaign.period))
      .filter((x): x is TemplateInput => Boolean(x)),
    settings: src.settings(c.campaign),
  };
}

export function evaluate(src: EvalSource, subId: string, overrideValues?: MaterializedValues): Evaluation | null {
  const c = contextOf(src, subId);
  if (!c) return null;
  const key = overrideValues
    ? null
    : [validationEnabled() ? 'v1' : 'v0', stamp(c.sub), ...c.siblings.map(stamp), stamp(c.prev), ...c.subs.map((x) => stamp(x.s)), src.settings(c.campaign).updatedAt ?? '', c.template.updatedAt].join('|');
  if (key) {
    const hit = cache.get(key);
    if (hit) return hit;
  }
  const input = buildValidateInput(src, subId, overrideValues)!;
  // Django admin'da jadval tekshiruvi o'chirilgan bo'lsa — qoidalar ishlamaydi (server ham shunday)
  const { findings } = validationEnabled() ? validate(input) : { findings: [] };
  const res: Evaluation = { findings, score: templateScore(findings, input.settings, c.sub.justifications), input: input.current };
  if (key) {
    if (cache.size > 6000) cache.clear();
    cache.set(key, res);
  }
  return res;
}

/** Oldingi davr (stock) qiymatlari — grid tooltip'i uchun */
export function previousValues(src: EvalSource, subId: string): { period: PeriodKey; values: ValueGrid } | null {
  const c = contextOf(src, subId);
  if (!c?.prev || c.prev.status === 'missed' || c.prev.status === 'not_started') return null;
  const input = inputFor(src, c.prev, previousStockPeriod(c.campaign.period));
  if (!input) return null;
  return { period: previousStockPeriod(c.campaign.period), values: prepare(input).grid.values };
}

/** Shakl bali ko'rsatish uchun: "yangi ball − qaytarilganlik jarimasi" (7-bo'lim).
 *  Qotirilgan ball (frozenScore) jarimasiz saqlanadi — e'lon bali jarimani bir marta, e'lon darajasida ayiradi. */
function withReturnPenalty(src: EvalSource, sub: SubmissionRecord, raw: number): number {
  if (!sub.returnCount) return raw;
  const settings = src.settings(src.campaign(sub.campaignId));
  return Math.max(0, raw - sub.returnCount * settings.returnedForRevision.penalty);
}

export interface OrgCampaignResult {
  orgId: string;
  campaignId: string;
  parts: { code: string; weight: number; subId: string; status: SubmissionRecord['status']; score: number | null; findings: number; errors: number; warnings: number; blockers: number }[];
  score: CampaignScore | null;
  submitted: number;
  total: number;
  onTime: number;
  completeness: number;
}

/** Tashkilotning e'lon bo'yicha bali: shakllar vaznli o'rtachasi − kechikish − qaytarilganlik */
export function orgCampaignResult(src: EvalSource, campaignId: string, orgId: string): OrgCampaignResult | null {
  const campaign = src.campaign(campaignId);
  if (!campaign) return null;
  const settings = src.settings(campaign);
  const subs = src.orgSubmissions(campaignId, orgId);
  if (!subs.length) return null;
  const parts = subs.map((s) => {
    const t = src.template(s.templateId)!;
    const ev = s.status === 'not_started' || s.status === 'missed' ? null : evaluate(src, s.id);
    const f = ev?.findings ?? [];
    return {
      code: t.code,
      // yagona manba — global sozlamalardagi vazn (konstruktordagi shablon vazni ishlatilmaydi)
      weight: templateWeight(settings, t.code),
      subId: s.id,
      status: s.status,
      score: partScore(src, s, campaign),
      findings: f.length,
      errors: f.filter((x) => x.severity === 'error').length,
      warnings: f.filter((x) => x.severity === 'warning').length,
      blockers: f.filter((x) => x.severity === 'block').length,
    };
  });
  const submittedStatuses = ['submitted', 'in_review', 'accepted'];
  const submitted = subs.filter((s) => submittedStatuses.includes(s.status)).length;
  const onTime = subs.filter((s) => submittedStatuses.includes(s.status) && !(s.lateDays && s.lateDays > 0)).length;
  const late = Math.max(0, ...subs.map((s) => s.lateDays ?? 0));
  const returns = subs.reduce((a, s) => a + s.returnCount, 0);
  const scored = parts.filter((p): p is (typeof parts)[number] & { score: number } => p.score !== null);
  const score = scored.length
    ? campaignScore(
        scored.map((p) => ({ code: p.code, score: p.score, weight: p.weight })),
        { lateDays: late, returnCount: returns },
        settings,
        campaign.latePolicy,
      )
    : null;
  const completeness = subs.length ? subs.reduce((a, s) => a + fillRatio(src, s), 0) / subs.length : 0;
  return { orgId, campaignId, parts, score, submitted, total: subs.length, onTime, completeness };
}

export function clearEvaluationCache() {
  cache.clear();
  fillCache.clear();
}

/** Shu ulushdagi ko'rsatkich qatorlari to'ldirilsa shakl to'liq hisoblanadi: ko'p shakllarda bir qism qatorlar
 *  tabiiy ravishda bo'sh (masalan "Boshqalar"), shuning uchun 100% talab qilinmaydi */
export const FILL_FULL_AT = 0.6;

const fillCache = new Map<string, number>();

/**
 * To'ldirilganlik (0..1): haqiqatda to'ldirilgan ko'rsatkich qatorlari ulushi / FILL_FULL_AT.
 * Holatdan qat'i nazar haqiqiy qiymatlardan hisoblanadi — yuborilgan bo'sh shakl 100% ko'rinmaydi.
 */
export function fillRatio(src: EvalSource, sub: SubmissionRecord): number {
  if (sub.status === 'missed') return 0;
  const t = src.template(sub.templateId);
  if (!t) return 0;
  const key = `${sub.id}@${sub.updatedAt}#${t.id}@${t.updatedAt}`;
  const hit = fillCache.get(key);
  if (hit !== undefined) return hit;
  const m = src.materialize(sub);
  const st = fillStats(getModel(t, m.dynamicRows), m.values);
  const ratio = st.rows ? Math.min(1, st.filledRows / Math.max(1, st.rows * FILL_FULL_AT)) : 1;
  if (fillCache.size > 8000) fillCache.clear();
  fillCache.set(key, ratio);
  return ratio;
}

/** Ko'rsatish uchun shakl bali: qotirilgan (yuborilgan) yoki joriy hisob, qaytarilganlik jarimasi bilan */
export function subScore(src: EvalSource, sub: SubmissionRecord): number | null {
  if (sub.status === 'missed') return 0;
  if (sub.status === 'not_started') return null;
  if (sub.frozenScore !== undefined && LOCKED.includes(sub.status)) return withReturnPenalty(src, sub, sub.frozenScore);
  const ev = evaluate(src, sub.id);
  return ev ? withReturnPenalty(src, sub, ev.score.total) : null;
}
