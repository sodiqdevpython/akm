// Mutatsiyalar (amallar). Har bir amal — do'kon ustidagi sinxron "yadro" funksiya (COMMANDS reyestrida nomi bilan).
// Eksport qilinadigan reportsApi/reviewApi/… — shu yadrolar ustidagi o'ram:
//  • lokal rejim (backend yo'q): amal brauzerda bajariladi (oldingidek, tarmoq kechikishi imitatsiyasi bilan);
//  • backend rejimi: amal darhol (optimistik) bajariladi va services/sync.ts orqali serverga yuboriladi
//    (POST /api/commands) — server xuddi shu yadroni o'z do'konida bajaradi, natija (server haqiqati) qaytib keladi.
// Identifikatorlar amal urug'idan (seed) hosil qilinadi — mijoz va serverda bir xil (services/commandContext.ts).
// Fayl React'siz: serverda (lib/server) ham import qilinadi.

import type {
  AppNotification,
  Attachment,
  Campaign,
  CellComment,
  CellValue,
  Finding,
  Justification,
  ModerationRequest,
  OrgLevel,
  Organization,
  PeriodKey,
  ReportTemplate,
  Role,
  RowNode,
  ScoringSettings,
  StatusEvent,
  SubmissionStatus,
  ValueGrid,
} from '@/types';
import { lateDays, templateScore } from '@/lib/scoring';
import { getModel } from '@/lib/validation/engine';
import { periodTitle } from '@/lib/periods';
import { effectiveDeadline, evaluate } from './evaluation';
import { batch, dbStore as db, getSource, markDirty, markDirtyMany, pushNotification, type DbState } from './dbStore';
import { currentActor, newSeed, runWithContext, uid } from './commandContext';
import { isoTz, type SubmissionRecord } from './mock/world';
import { registerTemplates } from './mock/values';
import { templatePrecheck } from '@/lib/validation/precheck';
import { renameTemplateCode } from '@/lib/templates/refactor';

const wait = (ms = 220) => new Promise((r) => setTimeout(r, ms));
const nowIso = () => isoTz(new Date());

/* ───────────────────────── amallar infratuzilmasi ───────────────────────── */

/** Serverga yuboriladigan amal chaqiruvi */
export interface CommandCall {
  name: string;
  args: unknown[];
  seed: string;
}

type Impl = (...args: never[]) => unknown;
const COMMANDS = new Map<string, Impl>();

/** Backend rejimida amallar shu yerga uzatiladi (services/sync.ts); lokal rejimda — null */
let sink: ((call: CommandCall) => void) | null = null;

export function setCommandSink(fn: ((call: CommandCall) => void) | null) {
  sink = fn;
}

/** DRF backend rejimi (services/drf.ts): amallar brauzerda emas, REST orqali serverda bajariladi */
export interface RemoteExecutor {
  run(name: string, args: unknown[]): Promise<unknown>;
  background(name: string, args: unknown[]): void;
}
let remote: RemoteExecutor | null = null;

export function setRemoteExecutor(r: RemoteExecutor | null) {
  remote = r;
}

export function isCommand(name: string): boolean {
  return COMMANDS.has(name);
}

export function commandNames(): string[] {
  return [...COMMANDS.keys()];
}

export class UnknownCommandError extends Error {
  constructor(name: string) {
    super(`Noma'lum amal: ${name}`);
    this.name = 'UnknownCommandError';
  }
}

/** Amalni nomi bo'yicha bajaradi (server; mijozda — kutilayotgan amallarni server holati ustida qayta qo'llash) */
export function runCommand(name: string, args: unknown[], ctx: { seed: string; actor?: { userId: string | null; role: Role | null } }): unknown {
  const impl = COMMANDS.get(name);
  if (!impl) throw new UnknownCommandError(name);
  return runWithContext(ctx, () => (impl as (...a: unknown[]) => unknown)(...args));
}

const DATA_KEYS = ['submissions', 'templates', 'campaigns', 'orgs', 'genOrgs', 'settings', 'notifications', 'moderation'] as const;
function dataChanged(a: DbState, b: DbState): boolean {
  return DATA_KEYS.some((k) => a[k] !== b[k]);
}

function invoke<A extends unknown[], R>(name: string, impl: (...a: A) => R, args: A, opts: { skipIfNoop?: boolean } = {}): R {
  const seed = newSeed();
  const before = db.getState();
  const result = runWithContext({ seed }, () => impl(...args));
  if (sink && !(opts.skipIfNoop && !dataChanged(before, db.getState()))) sink({ name, args, seed });
  return result;
}

/** Ro'yxatga oladi va o'ram qaytaradi: asinxron (lokal rejimda — tarmoq kechikishi imitatsiyasi) */
function asyncCommand<A extends unknown[], R>(name: string, impl: (...a: A) => R, delay = 0): (...a: A) => Promise<R> {
  COMMANDS.set(name, impl as unknown as Impl);
  return async (...args: A) => {
    if (remote) return (await remote.run(name, args)) as R;
    if (!sink && delay) await wait(delay);
    return invoke(name, impl, args);
  };
}

/** Ro'yxatga oladi va sinxron o'ram qaytaradi (natija darhol kerak — masalan, yangi shablon id'si) */
function syncCommand<A extends unknown[], R>(name: string, impl: (...a: A) => R, opts: { skipIfNoop?: boolean } = {}): (...a: A) => R {
  COMMANDS.set(name, impl as unknown as Impl);
  return (...args: A) => {
    if (remote) {
      // tizim amallari (eslatmalar) serverda; qolgan sinxron amallar do'konda darhol, serverga — fonda
      if (name.startsWith('system.')) return undefined as R;
      const result = runWithContext({ seed: newSeed() }, () => impl(...args));
      remote.background(name, args);
      return result;
    }
    return invoke(name, impl, args, opts);
  };
}

function actor(): { name: string; role: Role } {
  const s = currentActor();
  const user = db.getState().users.find((u) => u.id === s.userId);
  return { name: user?.fullName ?? 'Foydalanuvchi', role: s.role ?? 'akm' };
}

function shortName(full: string) {
  const [sur, first, pat] = full.split(' ');
  return `${sur} ${first?.[0] ?? ''}.${pat?.[0] ?? ''}.`;
}

function event(from: SubmissionStatus | null, to: SubmissionStatus, note?: string, cells?: string[], score?: number): StatusEvent {
  const a = actor();
  return { id: uid('ev'), from, to, at: nowIso(), by: shortName(a.name), byRole: a.role, note, cells, score };
}

function putSubmission(sub: SubmissionRecord) {
  db.setState((s) => ({ submissions: { ...s.submissions, [sub.id]: sub } }));
  markDirty('submissions', sub.id);
}

function getSub(id: string): SubmissionRecord {
  const s = db.getState().submissions[id];
  if (!s) throw new Error('Hisobot topilmadi');
  return s;
}

/** AKM tahrirlay oladigan holatlar */
const EDITABLE: SubmissionStatus[] = ['not_started', 'draft', 'returned'];

/** AKM faqat o'z tashkilotining hisobotini o'zgartira oladi; rahbar hech narsani o'zgartirmaydi */
function assertOwnOrg(orgId: string) {
  const s = currentActor();
  if (s.role === 'leader') throw new Error("Rahbar rejimida o'zgartirish mumkin emas");
  if (s.role !== 'akm') return;
  const user = db.getState().users.find((u) => u.id === s.userId);
  if (user?.orgId && user.orgId !== orgId) throw new Error('Bu hisobot sizning tashkilotingizga tegishli emas');
}

/** Bildirishnoma matni uchun sana: "2026-10-18T18:00+05:00" → "18.10.2026 18:00" (ISO Toshkent vaqtida saqlanadi) */
function fmtLocal(iso: string): string {
  return `${iso.slice(8, 10)}.${iso.slice(5, 7)}.${iso.slice(0, 4)} ${iso.slice(11, 16)}`;
}

export function notify(n: Omit<AppNotification, 'id' | 'at' | 'read'>, id?: string) {
  // batch() ichida to'planadi; har auditoriya uchun eng so'nggi 300 tasi saqlanadi (store.capNotifications)
  pushNotification({ ...n, id: id ?? uid('n'), at: nowIso(), read: false });
}

/**
 * Muddat eslatmalari (e'londagi `reminders`: masalan 3 va 1 kun oldin) — hali yubormagan AKMlarga.
 * Har bir (e'lon, tashkilot, kun) uchun bir marta: barqaror id bilan takrorlanmaydi.
 */
export const syncDeadlineReminders = syncCommand('system.syncDeadlineReminders', () => batch(() => syncReminders(new Date())), { skipIfNoop: true });

function syncReminders(now: Date) {
  const st = db.getState();
  const existing = new Set(st.notifications.map((n) => n.id));
  const pendingByCampaign = new Map<string, Set<string>>();
  for (const s of Object.values(st.submissions)) {
    if (!EDITABLE.includes(s.status)) continue;
    const set = pendingByCampaign.get(s.campaignId) ?? new Set<string>();
    set.add(s.orgId);
    pendingByCampaign.set(s.campaignId, set);
  }
  for (const c of Object.values(st.campaigns)) {
    if (c.status !== 'published' || !c.reminders?.length) continue;
    for (const orgId of pendingByCampaign.get(c.id) ?? []) {
      const deadline = new Date(effectiveDeadline(c, orgId));
      const left = deadline.getTime() - now.getTime();
      if (left <= 0) continue;
      // eng yaqin kelgan eslatma (masalan 1 kun qolganda — faqat "1 kun")
      const due = [...c.reminders].sort((a, b) => a - b).find((d) => left <= d * 86_400_000);
      if (due === undefined) continue;
      const id = `rem-${c.id}-${orgId}-${due}`;
      if (existing.has(id)) continue;
      notify(
        { userRole: 'akm', orgId, kind: 'deadline_soon', title: `Muddatga ${due} kun qoldi`, body: `${c.title}: hisobotlarni ${fmtLocal(effectiveDeadline(c, orgId))} gacha yuboring.`, href: '/akm/reports' },
        id,
      );
    }
  }
}

/** Dangasa (generator) qiymatlarni aniq qiymatlarga aylantiradi — tahrirdan oldin */
export function materializeSubmission(id: string): SubmissionRecord {
  const sub = getSub(id);
  if (!sub.gen) return sub;
  const m = getSource().materialize(sub);
  const genAttachments = m.attachments.filter((a) => !sub.attachments.some((b) => b.id === a.id));
  const next: SubmissionRecord = { ...sub, values: m.values, dynamicRows: m.dynamicRows, attachments: [...sub.attachments, ...genAttachments], gen: undefined };
  putSubmission(next);
  return next;
}

/* ───────────────────────── Hisobotlar (AKM) ───────────────────────── */

const reportsCore = {
  saveValues(id: string, values: ValueGrid, dynamicRows?: Record<string, RowNode[]>) {
    const cur = getSub(id);
    // yuborilgan / qabul qilingan / yopilgan hisobot qiymatlari o'zgarmaydi
    if (!EDITABLE.includes(cur.status)) return;
    assertOwnOrg(cur.orgId);
    const sub = materializeSubmission(id);
    let status = sub.status;
    const history = [...sub.history];
    // qaytarilgan hisobot qayta yuborilguncha "qaytarilgan" holatida qoladi: sabab banneri,
    // "Qaytarilgan" bo'limi va ustuvor ishlar ro'yxati tuzatish davomida yo'qolmasin
    if (status === 'not_started') {
      history.push(event('not_started', 'draft'));
      status = 'draft';
    }
    putSubmission({ ...sub, values, dynamicRows: dynamicRows ?? sub.dynamicRows, status, history, updatedAt: nowIso() });
  },

  addComment(id: string, c: Omit<CellComment, 'id' | 'at' | 'author' | 'authorRole'>): CellComment {
    assertOwnOrg(getSub(id).orgId);
    const sub = materializeSubmission(id);
    const a = actor();
    const comment: CellComment = { ...c, id: uid('c'), at: nowIso(), author: shortName(a.name), authorRole: a.role };
    putSubmission({ ...sub, comments: [...sub.comments.filter((x) => !(x.cell === c.cell && x.kind === c.kind && c.kind === 'na_reason')), comment], updatedAt: nowIso() });
    return comment;
  },

  resolveComment(id: string, commentId: string) {
    const sub = getSub(id);
    putSubmission({ ...sub, comments: sub.comments.map((c) => (c.id === commentId ? { ...c, resolved: true } : c)) });
  },

  addAttachment(id: string, file: { name: string; size: number; mime: string; dataUrl?: string }, rowCode?: string): Attachment {
    assertOwnOrg(getSub(id).orgId);
    const sub = materializeSubmission(id);
    const a = actor();
    const att: Attachment = { id: uid('att'), ...file, uploadedAt: nowIso(), uploadedBy: shortName(a.name), rowCode };
    putSubmission({ ...sub, attachments: [...sub.attachments, att], updatedAt: nowIso() });
    return att;
  },

  removeAttachment(id: string, attId: string) {
    const cur = getSub(id);
    assertOwnOrg(cur.orgId);
    if (!EDITABLE.includes(cur.status)) throw new Error("Yuborilgan hisobotdan faylni o'chirib bo'lmaydi");
    const sub = materializeSubmission(id);
    putSubmission({ ...sub, attachments: sub.attachments.filter((a) => a.id !== attId), updatedAt: nowIso() });
  },

  justify(id: string, finding: Finding, text: string) {
    assertOwnOrg(getSub(id).orgId);
    const sub = materializeSubmission(id);
    const a = actor();
    const j: Justification = {
      id: uid('j'),
      findingKey: finding.key,
      ruleId: finding.ruleId,
      text,
      author: shortName(a.name),
      createdAt: nowIso(),
      status: 'pending',
      // izoh shu qiymatlar uchun yozildi — qiymat o'zgarsa izoh eskiradi va qayta asoslash kerak
      valueStamp: finding.stamp,
    };
    putSubmission({ ...sub, justifications: [...sub.justifications.filter((x) => x.findingKey !== finding.key), j], updatedAt: nowIso() });
    // tahrirlanayotgan (qoralama / qaytarilgan) hisobot izohlari yuborilganda boshqaruvchiga yetadi
    if (!EDITABLE.includes(sub.status)) {
      notify({ userRole: 'manager', kind: 'justification_received', title: 'Asoslash izohi keldi', body: `${orgName(sub.orgId)} — ${finding.ruleId}: ${text.slice(0, 80)}`, href: `/manager/review/${sub.id}` });
    }
  },

  /**
   * Bir yoki bir nechta shaklni yuborish. Hammasi yoki hech biri: avval barcha shakllar tekshiriladi,
   * bittasida bloklovchi xato bo'lsa — hech narsa yozilmaydi.
   */
  submit(ids: string[]) {
    const src = getSource();
    const ready = ids.map((id) => {
      const cur = getSub(id);
      assertOwnOrg(cur.orgId);
      const code = src.template(cur.templateId)?.code ?? id;
      if (!EDITABLE.includes(cur.status)) throw new Error(`${code}: hisobot allaqachon yuborilgan`);
      const campaign = src.campaign(cur.campaignId);
      if (!campaign || campaign.status !== 'published') throw new Error(`${code}: hisobot yuborish yopilgan`);
      if (new Date(campaign.opensAt).getTime() > Date.now()) throw new Error(`${code}: hisobot yuborish hali ochilmagan — ${fmtLocal(campaign.opensAt)} dan boshlab yuborish mumkin`);
      const sub = materializeSubmission(id);
      const ev = evaluate(getSource(), id);
      if (!ev) throw new Error("Baholab bo'lmadi");
      if (ev.findings.some((f) => f.ruleType === 'not_empty' && f.severity === 'block')) throw new Error(`${code}: shakl bo'sh — kamida bitta ko'rsatkich kiriting`);
      if (ev.score.blockers > 0) throw new Error(`${code}: bloklovchi xatolar tuzatilmagan`);
      return { sub, ev, campaign };
    });
    for (const { sub, ev, campaign } of ready) {
      // qaytarilganlik jarimasi shaklga emas, e'lon baliga qo'llanadi (7-bo'lim)
      const frozen = ev.score.total;
      // kechikish birinchi yuborilgan sanadan hisoblanadi — qaytarilib qayta yuborilgani kechikish emas
      const late = sub.versions.length ? sub.lateDays ?? 0 : lateDays(nowIso(), effectiveDeadline(campaign, sub.orgId));
      const history = [...sub.history];
      history.push(event(sub.status, 'submitted', sub.returnCount ? 'Tuzatilib qayta yuborildi' : undefined, undefined, frozen));
      putSubmission({
        ...sub,
        status: 'submitted',
        submittedAt: nowIso(),
        lateDays: late || undefined,
        frozenScore: frozen,
        findings: ev.findings,
        score: ev.score,
        // oldingi tur izohlari tuzatildi deb hisoblanadi
        comments: sub.comments.map((c) => (c.kind === 'manager' && !c.resolved ? { ...c, resolved: true } : c)),
        history,
        versions: [...sub.versions, { version: sub.versions.length + 1, at: nowIso(), values: structuredClone(sub.values), score: frozen }],
        updatedAt: nowIso(),
      });
      notify({
        userRole: 'manager',
        kind: 'report_received',
        title: sub.returnCount ? 'Tuzatilgan hisobot qayta yuborildi' : 'Yangi hisobot keldi',
        body: `${orgName(sub.orgId)} — ${src.template(sub.templateId)?.title} (${Math.max(0, frozen - sub.returnCount * src.settings(campaign).returnedForRevision.penalty)} ball)`,
        href: `/manager/review/${sub.id}`,
      });
    }
  },
};

export const reportsApi = {
  saveValues: asyncCommand('reportsApi.saveValues', reportsCore.saveValues),
  addComment: asyncCommand('reportsApi.addComment', reportsCore.addComment, 80),
  resolveComment: asyncCommand('reportsApi.resolveComment', reportsCore.resolveComment),
  addAttachment: asyncCommand('reportsApi.addAttachment', reportsCore.addAttachment, 300),
  removeAttachment: asyncCommand('reportsApi.removeAttachment', reportsCore.removeAttachment),
  justify: asyncCommand('reportsApi.justify', reportsCore.justify, 150),
  submit: asyncCommand('reportsApi.submit', reportsCore.submit, 500),
};

export { effectiveDeadline };

/** Yuborishda qotirilgan topilmalar asosida ball (keyingi tahrirlar ta'sir qilmaydi) */
function frozenFromFindings(sub: SubmissionRecord): number {
  const settings = getSource().settings(getSource().campaign(sub.campaignId));
  return templateScore(sub.findings, settings, sub.justifications).total;
}

function orgName(id: string) {
  return db.getState().orgs[id]?.shortName ?? id;
}

/* ───────────────────────── Ko'rib chiqish (Boshqaruvchi) ───────────────────────── */

/** Boshqaruvchi qarorini kutayotgan holatlar */
const REVIEWABLE: SubmissionStatus[] = ['submitted', 'in_review'];

/** Hisobot topilmalari: yuborishda qotirilganlari, bo'lmasa (generator hisobotlar) — joriy baho */
function findingsOf(sub: SubmissionRecord): Finding[] {
  return sub.findings.length ? sub.findings : evaluate(getSource(), sub.id)?.findings ?? [];
}

/**
 * Qaror kutayotgan asoslash izohlari — faqat hisobotdagi mavjud topilmalarga tegishlilari
 * (topilmasi yo'qolgan izohga boshqaruvchi qaror bera olmaydi, shuning uchun u qabulni to'smaydi).
 */
export function pendingJustifications(sub: SubmissionRecord, findings: Finding[] = findingsOf(sub)): Justification[] {
  const keys = new Set(findings.map((f) => f.key));
  return sub.justifications.filter((j) => j.status === 'pending' && keys.has(j.findingKey));
}

/** Ommaviy qabulga yaroqli "toza" hisobot: qaror kutmoqda, bloklovchi/xato topilmasi va kutilayotgan izohi yo'q */
export function isCleanForBulkAccept(sub: SubmissionRecord): boolean {
  if (!REVIEWABLE.includes(sub.status)) return false;
  const findings = findingsOf(sub);
  return !findings.some((f) => f.severity === 'block' || f.severity === 'error') && pendingJustifications(sub, findings).length === 0;
}

/** "Yuborilgan" → "ko'rib chiqilmoqda" — boshqaruvchining birinchi amalida (izoh, qaror, qaytarish, qabul) */
function beginReview(sub: SubmissionRecord): SubmissionRecord {
  if (sub.status !== 'submitted') return sub;
  return { ...sub, status: 'in_review', history: [...sub.history, event('submitted', 'in_review')] };
}

/** Bitta hisobotni qabul qilish (tekshiruvlar chaqiruvchida) — yakka va ommaviy qabul uchun umumiy */
function acceptOne(id: string, note?: string) {
  const sub = materializeSubmission(id);
  // ball yuborilgan paytdagi holat bo'yicha qotirilgan; mock (generator) hisobotlarda topilmalar saqlanmagan bo'lsa — joriy baho
  const score = sub.findings.length ? frozenFromFindings(sub) : sub.frozenScore ?? evaluate(getSource(), id)?.score.total ?? 0;
  const reviewing = beginReview(sub);
  const history = [...reviewing.history, event('in_review', 'accepted', note, undefined, score)];
  putSubmission({ ...reviewing, status: 'accepted', acceptedAt: nowIso(), frozenScore: score, history, updatedAt: nowIso() });
  const t = getSource().template(sub.templateId);
  const shown = Math.max(0, score - sub.returnCount * getSource().settings(getSource().campaign(sub.campaignId)).returnedForRevision.penalty);
  notify({ userRole: 'akm', orgId: sub.orgId, kind: 'report_accepted', title: `Hisobot qabul qilindi: ${t?.title}`, body: `Yakuniy ball: ${shown}`, href: `/akm/reports/${sub.id}` });
}

const reviewCore = {
  /** Ko'rib chiqishni qo'lda boshlash. Ochishning o'zi holatni o'zgartirmaydi — birinchi amal (izoh, qaror) o'zgartiradi. */
  startReview(id: string) {
    const sub = getSub(id);
    if (sub.status !== 'submitted') return;
    putSubmission({ ...beginReview(sub), updatedAt: nowIso() });
  },

  decideJustification(id: string, justificationId: string, accept: boolean, note?: string) {
    const cur = getSub(id);
    // qabul qilingan hisobot bali yakuniy — keyingi qaror uni o'zgartirmasligi kerak
    if (cur.status === 'accepted' || cur.status === 'missed') throw new Error("Hisobot yakunlangan — izoh bo'yicha qaror berib bo'lmaydi");
    const sub = materializeSubmission(id);
    const a = actor();
    const target = sub.justifications.find((j) => j.id === justificationId);
    if (!target) throw new Error('Izoh topilmadi');
    if (target.status !== 'pending') throw new Error("Izoh bo'yicha qaror allaqachon berilgan");
    // izoh qaysi qiymat uchun yozilgan bo'lsa, qaror ham shunga tegishli; muhrsiz eski izohga joriy (yuborilgan) qiymat muhri qo'yiladi
    const current = sub.findings.find((f) => f.key === target.findingKey) ?? evaluate(getSource(), id)?.findings.find((f) => f.key === target.findingKey);
    if (accept && target.valueStamp && current?.stamp && target.valueStamp !== current.stamp) {
      throw new Error("Izoh eski qiymat uchun yozilgan — qiymat o'zgargan, qabul qilib bo'lmaydi");
    }
    const justifications = sub.justifications.map((j) =>
      j.id === justificationId
        ? { ...j, status: accept ? ('accepted' as const) : ('rejected' as const), decidedAt: nowIso(), decidedBy: shortName(a.name), decisionNote: note, valueStamp: j.valueStamp ?? current?.stamp }
        : j,
    );
    let next: SubmissionRecord = { ...beginReview(sub), justifications, updatedAt: nowIso() };
    // qotirilgan ball yuborilgandagi topilmalardan qayta hisoblanadi (izoh qabul qilinsa ogohlantirish bali qaytariladi)
    if (next.frozenScore !== undefined && next.findings.length) {
      const settings = getSource().settings(getSource().campaign(sub.campaignId));
      const score = templateScore(next.findings, settings, justifications);
      next = { ...next, frozenScore: score.total, score };
    }
    putSubmission(next);
    const j = justifications.find((x) => x.id === justificationId)!;
    notify({
      userRole: 'akm',
      orgId: sub.orgId,
      kind: 'justification_decided',
      title: accept ? 'Izohingiz qabul qilindi' : 'Izohingiz rad etildi',
      body: `${j.ruleId}: ${accept ? 'ball qaytarildi' : note ?? ''}`,
      href: `/akm/reports/${sub.id}`,
    });
  },

  accept(id: string, note?: string) {
    const cur = getSub(id);
    // ikki marta bosish yoki eskirgan sahifa — qayta qabul qilinmaydi
    if (!REVIEWABLE.includes(cur.status)) return;
    // qabuldan keyin izoh qarori ballni o'zgartirmasligi uchun — avval barcha izohlarga qaror beriladi
    const pending = pendingJustifications(cur).length;
    if (pending) throw new Error(`${pending} ta asoslash izohi qaror kutmoqda — avval izohlarga qaror bering`);
    acceptOne(id, note);
  },

  /**
   * Toza hisobotlarni ommaviy qabul qilish (bloklovchi/xato topilmasi va kutilayotgan izohi yo'qlar).
   * Yaroqsizlari (holati o'zgargan, xatosi bor) o'tkazib yuboriladi.
   */
  bulkAccept(ids: string[]): { accepted: string[]; skipped: string[] } {
    const accepted: string[] = [];
    const skipped: string[] = [];
    batch(() => {
      for (const id of ids) {
        const sub = db.getState().submissions[id];
        if (!sub || !isCleanForBulkAccept(sub)) {
          skipped.push(id);
          continue;
        }
        acceptOne(id);
        accepted.push(id);
      }
    });
    return { accepted, skipped };
  },

  return(id: string, reason: string, cells: { cell: string; text: string }[]) {
    const cur = getSub(id);
    if (!REVIEWABLE.includes(cur.status)) return;
    // yopilgan e'londa AKM qayta yubora olmaydi — qaytarilgan hisobot osilib qoladi
    if (getSource().campaign(cur.campaignId)?.status !== 'published') throw new Error("Hisobot yuborish yopilgan — hisobotni qaytarib bo'lmaydi, faqat qabul qilish mumkin");
    const sub = beginReview(materializeSubmission(id));
    const a = actor();
    const comments: CellComment[] = cells.map((c) => ({ id: uid('c'), cell: c.cell, text: c.text, kind: 'manager', author: shortName(a.name), authorRole: 'manager', at: nowIso() }));
    const history = [...sub.history];
    const allCells = Array.from(new Set([...sub.comments.filter((c) => c.kind === 'manager' && !c.resolved).map((c) => c.cell), ...cells.map((c) => c.cell)]));
    history.push(event('in_review', 'returned', reason, allCells));
    putSubmission({
      ...sub,
      status: 'returned',
      returnCount: sub.returnCount + 1,
      frozenScore: undefined,
      comments: [...sub.comments, ...comments],
      history,
      updatedAt: nowIso(),
    });
    const t = getSource().template(sub.templateId);
    notify({ userRole: 'akm', orgId: sub.orgId, kind: 'report_returned', title: `Hisobot qaytarildi: ${t?.title}`, body: reason, href: `/akm/reports/${sub.id}` });
  },

  commentCell(id: string, cell: string, text: string): CellComment {
    const comment = reportsCore.addComment(id, { cell, text, kind: 'manager' });
    const sub = getSub(id);
    if (sub.status === 'submitted') putSubmission({ ...beginReview(sub), updatedAt: nowIso() });
    return comment;
  },
};

export const reviewApi = {
  startReview: asyncCommand('reviewApi.startReview', reviewCore.startReview),
  decideJustification: asyncCommand('reviewApi.decideJustification', reviewCore.decideJustification, 150),
  accept: asyncCommand('reviewApi.accept', reviewCore.accept, 300),
  bulkAccept: asyncCommand('reviewApi.bulkAccept', reviewCore.bulkAccept, 400),
  return: asyncCommand('reviewApi.return', reviewCore.return, 300),
  commentCell: asyncCommand('reviewApi.commentCell', reviewCore.commentCell, 80),
};

/* ───────────────────────── E'lonlar ───────────────────────── */

export interface CampaignDraft {
  title: string;
  period: Campaign['period'];
  templateIds: { templateId: string; version: number }[];
  audience: { levels: OrgLevel[]; regionIds?: string[]; orgIds?: string[] };
  opensAt: string;
  deadline: string;
  reminders: number[];
  latePolicy: Campaign['latePolicy'];
}

export function audienceOrgs(aud: CampaignDraft['audience']): Organization[] {
  const orgs = Object.values(db.getState().orgs).filter((o) => o.level !== 'national' && o.status === 'active');
  if (aud.orgIds?.length) return orgs.filter((o) => aud.orgIds!.includes(o.id));
  return orgs.filter((o) => aud.levels.includes(o.level) && (!aud.regionIds?.length || aud.regionIds.includes(o.regionId)));
}

/**
 * Shu davr uchun e'lon qilingan yoki yopilgan e'lon (qoralamalar hisobga olinmaydi).
 * Bir davrga ikkinchi faol e'lon birinchisini indekslarda yashirib qo'yadi — shuning uchun ruxsat berilmaydi.
 */
export function periodCampaign(campaigns: Iterable<Campaign>, period: PeriodKey, excludeId?: string): Campaign | undefined {
  for (const c of campaigns) if (c.period === period && c.status !== 'draft' && c.id !== excludeId) return c;
  return undefined;
}

function assertPeriodFree(period: PeriodKey, excludeId?: string) {
  const taken = periodCampaign(Object.values(db.getState().campaigns), period, excludeId);
  if (taken) throw new Error(`${periodTitle(period)} uchun hisobot yuborish allaqachon mavjud: «${taken.title}»`);
}

/** Bir e'londa har bir shakl (kod) faqat bitta versiyada bo'ladi — hisobot id'si `sub-${cmp}-${org}-${code}` to'qnashmasligi uchun */
function assertUniqueTemplateCodes(templateIds: { templateId: string }[]) {
  const templates = db.getState().templates;
  const seen = new Set<string>();
  for (const { templateId } of templateIds) {
    const code = templates[templateId]?.code;
    if (!code) continue;
    if (seen.has(code)) throw new Error(`«${code}» shaklining bir nechta versiyasi tanlangan — har bir shakldan faqat bittasini qoldiring`);
    seen.add(code);
  }
}

/** E'lon qilinganda yaratiladigan hisobotlar: qamrovdagi tashkilot × uning darajasiga tegishli shakl */
export function publishPlan(c: Pick<Campaign, 'audience' | 'templateIds'>): { orgs: number; reports: { org: Organization; template: ReportTemplate }[] } {
  const templates = db.getState().templates;
  const reports: { org: Organization; template: ReportTemplate }[] = [];
  for (const org of audienceOrgs(c.audience)) {
    for (const { templateId } of c.templateIds) {
      const t = templates[templateId];
      if (t && t.appliesTo.includes(org.level)) reports.push({ org, template: t });
    }
  }
  return { orgs: new Set(reports.map((r) => r.org.id)).size, reports };
}

/** Tashkilotda hali yuborilmagan (boshlanmagan / qoralama / qaytarilgan) shakl bormi */
export function hasRemainingWork(subs: SubmissionRecord[]): boolean {
  return subs.some((s) => EDITABLE.includes(s.status));
}

/** E'lonni yopishdan oldingi xulosa (tasdiqlash oynasi va API tekshiruvi uchun) */
export function closePreview(c: Campaign, now = new Date()) {
  const src = getSource();
  const subs = (src.indexes.byCampaign.get(c.id) ?? []).map((id) => src.submission(id)!).filter(Boolean);
  const byOrg = new Map<string, SubmissionRecord[]>();
  for (const s of subs) byOrg.set(s.orgId, [...(byOrg.get(s.orgId) ?? []), s]);
  // alohida uzaytirilgan muddati hali tugamagan va ishi qolgan tashkilotlar
  const extendedOrgs = [...new Set(c.extensions.filter((e) => e.orgId !== null && new Date(e.deadline) > now).map((e) => e.orgId!))].filter((orgId) => hasRemainingWork(byOrg.get(orgId) ?? []));
  return {
    unsent: subs.filter((s) => s.status === 'not_started' || s.status === 'draft').length,
    returned: subs.filter((s) => s.status === 'returned').length,
    awaitingReview: subs.filter((s) => REVIEWABLE.includes(s.status)).length,
    extendedOrgs,
    deadlinePending: new Date(c.deadline) > now,
  };
}

const campaignsCore = {
  create(d: CampaignDraft, publish: boolean): string {
    assertPeriodFree(d.period);
    assertUniqueTemplateCodes(d.templateIds);
    const id = uid('cmp');
    const settings = db.getState().settings;
    const c: Campaign = {
      id,
      ...d,
      status: 'draft',
      extensions: [],
      createdAt: nowIso(),
      createdBy: currentActor().userId ?? 'u-manager',
      scoringSnapshot: structuredClone(settings),
    };
    db.setState((s) => ({ campaigns: { ...s.campaigns, [id]: c } }));
    markDirty('campaigns', id);
    if (publish) campaignsCore.publish(id);
    return id;
  },

  /** Qoralamani tahrirlash (faqat qoralama) */
  update(id: string, d: CampaignDraft) {
    const c = db.getState().campaigns[id];
    if (!c) throw new Error("Hisobot yuborish topilmadi");
    if (c.status !== 'draft') throw new Error("Faqat qoralama hisobot yuborishni tahrirlash mumkin");
    assertPeriodFree(d.period, id);
    assertUniqueTemplateCodes(d.templateIds);
    db.setState((s) => ({ campaigns: { ...s.campaigns, [id]: { ...c, ...d } } }));
    markDirty('campaigns', id);
  },

  /** Qoralamani o'chirish (e'lon qilingani o'chirilmaydi — unda hisobotlar bor) */
  remove(id: string) {
    const c = db.getState().campaigns[id];
    if (!c) return;
    if (c.status !== 'draft') throw new Error("Faqat qoralama hisobot yuborishni o'chirish mumkin");
    db.setState((s) => {
      const campaigns = { ...s.campaigns };
      delete campaigns[id];
      const dirty = { ...s.dirty, campaigns: { ...s.dirty.campaigns } };
      delete dirty.campaigns[id];
      return { campaigns, dirty };
    });
  },

  publish(id: string) {
    const c = db.getState().campaigns[id];
    if (!c) throw new Error("Hisobot yuborish topilmadi");
    // qayta e'lon qilish hisobotlarni (yuborilganlarini ham) boshlang'ich holatga qaytarib yuborardi
    if (c.status !== 'draft') throw new Error("Hisobot allaqachon yuborilgan");
    assertPeriodFree(c.period, id);
    assertUniqueTemplateCodes(c.templateIds);
    const plan = publishPlan(c);
    if (!plan.reports.length) throw new Error("Qamrovda hisobot yaratiladigan tashkilot yo'q");
    const subs: Record<string, SubmissionRecord> = {};
    for (const { org, template: t } of plan.reports) {
      const sid = `sub-${id}-${org.id}-${t.code}`;
      subs[sid] = {
        id: sid,
        campaignId: id,
        orgId: org.id,
        templateId: t.id,
        templateVersion: t.version,
        status: 'not_started',
        values: {},
        comments: [],
        attachments: [],
        findings: [],
        justifications: [],
        score: { base: 100, deductions: [], emptyRequired: { count: 0, penalty: 0 }, blockers: 0, total: 100 },
        returnCount: 0,
        history: [],
        versions: [],
        updatedAt: nowIso(),
      };
    }
    // ball sozlamalari e'lon qilingan paytdagi holat bo'yicha qotiriladi
    const scoringSnapshot = structuredClone(db.getState().settings);
    // bitta paket: hisobotlar + belgilar + bildirishnomalar — har hisobot uchun alohida setState (va saqlash) emas
    batch(() => {
      db.setState((s) => ({
        campaigns: { ...s.campaigns, [id]: { ...c, status: 'published', publishedAt: nowIso(), opensAt: new Date(c.opensAt) > new Date() ? nowIso() : c.opensAt, scoringSnapshot } },
        submissions: { ...s.submissions, ...subs },
      }));
      markDirtyMany('submissions', Object.keys(subs));
      markDirty('campaigns', id);
      // bildirishnoma faqat hisobot yaratilgan AKMlarga
      const perOrg = new Map<string, number>();
      for (const { org } of plan.reports) perOrg.set(org.id, (perOrg.get(org.id) ?? 0) + 1);
      for (const [orgId, n] of perOrg) {
        notify({ userRole: 'akm', orgId, kind: 'campaign_published', title: "Yangi hisobot yuborish", body: `${c.title} yuborildi. ${n} ta shakl.`, href: '/akm/reports' });
      }
    });
  },

  extend(id: string, orgId: string | null, deadline: string, reason: string) {
    const c = db.getState().campaigns[id];
    if (!c || c.status !== 'published') throw new Error("Faqat faol hisobot yuborish muddatini uzaytirish mumkin");
    const current = orgId === null ? c.deadline : effectiveDeadline(c, orgId);
    if (deadline <= current) throw new Error("Yangi muddat amaldagi muddatdan keyin bo'lishi kerak");
    const a = actor();
    const ext = { orgId, deadline, reason, at: nowIso(), by: shortName(a.name) };
    const next: Campaign = orgId === null ? { ...c, deadline, extensions: [...c.extensions, ext] } : { ...c, extensions: [...c.extensions, ext] };
    // muddat uzaytirilsa "missed" hisobotlar qayta ochiladi
    batch(() => {
      const subs = { ...db.getState().submissions };
      for (const s of Object.values(subs)) {
        if (s.campaignId !== id || s.status !== 'missed') continue;
        if (orgId !== null && s.orgId !== orgId) continue;
        subs[s.id] = { ...s, status: 'not_started', updatedAt: nowIso(), history: [...s.history, event('missed', 'not_started', `Muddat uzaytirildi: ${reason}`)] };
        markDirty('submissions', s.id);
      }
      db.setState((s) => ({ campaigns: { ...s.campaigns, [id]: next }, submissions: subs }));
      markDirty('campaigns', id);
      const targets = orgId !== null ? [orgId] : audienceOrgs(c.audience).map((o) => o.id);
      for (const t of targets) {
        notify({ userRole: 'akm', orgId: t, kind: 'reminder', title: 'Muddat uzaytirildi', body: `${c.title}: yangi muddat ${fmtLocal(deadline)}. ${reason}`, href: '/akm/dashboard' });
      }
    });
  },

  /**
   * E'lonni yopish: yuborilmagan va qaytarilgan hisobotlar "muddati o'tgan" (0 ball) bo'ladi.
   * Alohida uzaytirilgan muddati hali tugamagan tashkilotlar bo'lsa — faqat `includeExtended` bilan.
   */
  close(id: string, opts: { includeExtended?: boolean } = {}) {
    const c = db.getState().campaigns[id];
    if (!c) throw new Error("Hisobot yuborish topilmadi");
    if (c.status !== 'published') throw new Error("Faqat faol hisobot yuborishni yopish mumkin");
    const { extendedOrgs } = closePreview(c);
    if (extendedOrgs.length && !opts.includeExtended) throw new Error(`${extendedOrgs.length} ta tashkilotning uzaytirilgan muddati hali tugamagan — yopishni alohida tasdiqlang`);
    batch(() => {
      const subs = { ...db.getState().submissions };
      const missedCodes = new Map<string, string[]>();
      for (const s of Object.values(subs)) {
        if (s.campaignId !== id) continue;
        if (s.status === 'not_started' || s.status === 'draft' || s.status === 'returned') {
          subs[s.id] = { ...s, status: 'missed', updatedAt: nowIso(), gen: s.gen ? { ...s.gen } : undefined, history: [...s.history, event(s.status, 'missed', "Hisobot yuborish yopildi — hisobot yuborilmagan")] };
          missedCodes.set(s.orgId, [...(missedCodes.get(s.orgId) ?? []), getSource().template(s.templateId)?.code ?? '']);
          markDirty('submissions', s.id);
        }
      }
      db.setState((s) => ({ campaigns: { ...s.campaigns, [id]: { ...c, status: 'closed', closedAt: nowIso() } }, submissions: subs }));
      markDirty('campaigns', id);
      for (const [orgId, codes] of missedCodes) {
        notify({ userRole: 'akm', orgId, kind: 'deadline_missed', title: "Hisobot muddati o'tdi", body: `${c.title}: ${codes.join(', ')} yuborilmadi — 0 ball`, href: '/akm/reports' });
      }
    });
  },

  /** Eslatma — faqat faol e'londa va faqat ishi qolgan tashkilotlarga. Yuborilganlar soni qaytariladi. */
  remind(campaignId: string, orgIds: string[]): number {
    const c = db.getState().campaigns[campaignId];
    if (!c || c.status !== 'published') throw new Error("Eslatma faqat faol hisobot yuborish bo'yicha yuboriladi");
    const src = getSource();
    const targets = [...new Set(orgIds)].filter((orgId) => hasRemainingWork(src.orgSubmissions(campaignId, orgId)));
    batch(() => {
      for (const orgId of targets) {
        // tashkilot uchun uzaytirilgan muddat bo'lsa — o'sha ko'rsatiladi
        notify({ userRole: 'akm', orgId, kind: 'reminder', title: 'Eslatma: hisobotni topshiring', body: `${c.title} — muddat ${fmtLocal(effectiveDeadline(c, orgId))}`, href: '/akm/reports' });
      }
    });
    return targets.length;
  },

  /** Demo: boshqa AKMlar uchun mock javoblar (konstruktorda yaratilgan shakllar zanjirini ko'rsatish uchun) */
  simulateResponses(campaignId: string, share = 0.7) {
    const subs = { ...db.getState().submissions };
    const me = db.getState().users.find((u) => u.id === currentActor().userId)?.orgId;
    let i = 0;
    const touched: string[] = [];
    for (const s of Object.values(subs)) {
      if (s.campaignId !== campaignId || s.status !== 'not_started' || s.orgId === me) continue;
      if ((i++ % 10) / 10 >= share) continue;
      subs[s.id] = {
        ...s,
        status: 'accepted',
        gen: { errors: [] },
        submittedAt: nowIso(),
        acceptedAt: nowIso(),
        history: [event('not_started', 'draft'), event('draft', 'submitted'), event('in_review', 'accepted')],
        updatedAt: nowIso(),
      };
      touched.push(s.id);
    }
    batch(() => {
      db.setState({ submissions: subs });
      markDirtyMany('submissions', touched);
    });
  },
};

export const campaignsApi = {
  create: asyncCommand('campaignsApi.create', campaignsCore.create, 400),
  update: asyncCommand('campaignsApi.update', campaignsCore.update, 300),
  remove: asyncCommand('campaignsApi.remove', campaignsCore.remove, 200),
  publish: asyncCommand('campaignsApi.publish', campaignsCore.publish),
  extend: asyncCommand('campaignsApi.extend', campaignsCore.extend, 250),
  close: asyncCommand('campaignsApi.close', campaignsCore.close, 250),
  remind: asyncCommand('campaignsApi.remind', campaignsCore.remind, 250),
  simulateResponses: asyncCommand('campaignsApi.simulateResponses', campaignsCore.simulateResponses, 400),
};

/* ───────────────────────── Shablonlar (konstruktor) ───────────────────────── */

const allTemplates = () => Object.values(db.getState().templates);
const familyOf = (familyId: string, all: ReportTemplate[]) => all.filter((t) => t.familyId === familyId);

/** Oila kamida bir marta e'lon qilinganmi (e'lon qilingan yoki arxivdagi versiya bor) — kod shundan keyin qotadi */
export function familyEverPublished(familyId: string, all: ReportTemplate[] = allTemplates()): boolean {
  return familyOf(familyId, all).some((t) => t.status !== 'draft');
}

/** Oiladagi qoralama (oilada bittadan ortiq qoralama bo'lmaydi) */
export function familyDraft(familyId: string, all: ReportTemplate[] = allTemplates()): ReportTemplate | undefined {
  return familyOf(familyId, all).find((t) => t.status === 'draft');
}

/**
 * Shablon kodi muammosi (yoki null). Kod hisobot identifikatorlarida (`sub-…-${kod}`), havolalarda ("J1:…")
 * va vaznlarda ishlatiladi — shuning uchun arxivlanmagan oilalar orasida yagona bo'lishi shart.
 */
export function templateCodeProblem(code: string, familyId?: string, all: ReportTemplate[] = allTemplates()): string | null {
  if (!code) return "Kod bo'sh bo'lmasligi kerak";
  if (!/^[A-Z][A-Z0-9]*$/.test(code)) return "Kod lotin harfi bilan boshlanishi va faqat harf/raqamdan iborat bo'lishi kerak";
  if (code.length > 12) return 'Kod 12 belgidan oshmasligi kerak';
  const clash = all.find((t) => t.code === code && t.familyId !== familyId && familyOf(t.familyId, all).some((x) => x.status !== 'archived'));
  return clash ? `«${code}» kodi band — «${clash.title}» (v${clash.version}) shu kodda` : null;
}

/** Nusxa uchun bo'sh kod taklifi: J1 → J1X, J1X2, … */
export function suggestTemplateCode(base: string, all: ReportTemplate[] = allTemplates()): string {
  for (let i = 1; ; i++) {
    const c = `${base}X${i === 1 ? '' : i}`.slice(0, 12);
    if (!templateCodeProblem(c, undefined, all)) return c;
  }
}

export type NewVersionState = { kind: 'create' } | { kind: 'open-draft'; draftId: string } | { kind: 'disabled'; reason: string };

/** «Yangi versiya» tugmasi holati: oilada qoralama bo'lsa — uni ochish; faqat eng so'nggi e'lon qilingan/arxiv versiyadan yaratiladi */
export function newVersionState(t: ReportTemplate, all: ReportTemplate[] = allTemplates()): NewVersionState {
  const draft = familyDraft(t.familyId, all);
  if (draft) return draft.id === t.id ? { kind: 'disabled', reason: 'Bu versiya hali qoralama' } : { kind: 'open-draft', draftId: draft.id };
  const latest = Math.max(...familyOf(t.familyId, all).map((x) => x.version));
  if (t.version !== latest) return { kind: 'disabled', reason: `Yangi versiya eng so'nggi v${latest} dan yaratiladi` };
  return { kind: 'create' };
}

const templatesCore = {
  create(partial: Partial<ReportTemplate> & { code: string; title: string }): string {
    const problem = templateCodeProblem(partial.code, partial.familyId);
    if (problem) throw new Error(problem);
    const id = uid('tpl');
    const t: ReportTemplate = {
      id,
      familyId: partial.familyId ?? `fam-${partial.code}-${id}`,
      code: partial.code,
      title: partial.title,
      description: partial.description,
      kind: partial.kind ?? 'matrix',
      periodicity: partial.periodicity ?? 'quarter',
      version: partial.version ?? 1,
      status: 'draft',
      unit: partial.unit,
      columns: partial.columns ?? [],
      rows: partial.rows ?? [],
      rules: partial.rules ?? [],
      disabledCells: partial.disabledCells ?? [],
      scoring: partial.scoring ?? { maxScore: 100, weight: 10 },
      appliesTo: partial.appliesTo ?? ['region', 'district'],
      autoRuleOverrides: partial.autoRuleOverrides,
      sections: partial.sections,
      createdAt: nowIso(),
      updatedAt: nowIso(),
    };
    db.setState((s) => ({ templates: { ...s.templates, [id]: t } }));
    markDirty('templates', id);
    return id;
  },

  save(t: ReportTemplate) {
    const stored = db.getState().templates[t.id];
    if (!stored) throw new Error('Shablon topilmadi');
    if (stored.status !== 'draft' || t.status !== 'draft') throw new Error("E'lon qilingan versiyani o'zgartirib bo'lmaydi — yangi versiya yarating");
    if (stored.code !== t.code) {
      if (familyEverPublished(t.familyId)) throw new Error(`Kod e'lon qilingandan keyin o'zgarmaydi (${stored.code}) — hisobotlar va havolalar shu kodga bog'langan`);
      const problem = templateCodeProblem(t.code, t.familyId);
      if (problem) throw new Error(problem);
    }
    const next = { ...t, familyId: stored.familyId, version: stored.version, updatedAt: nowIso() };
    db.setState((s) => ({ templates: { ...s.templates, [t.id]: next } }));
    markDirty('templates', t.id);
  },

  publish(id: string) {
    const all = allTemplates();
    const t = db.getState().templates[id];
    if (!t) throw new Error('Shablon topilmadi');
    if (t.status !== 'draft') throw new Error("Faqat qoralamani e'lon qilish mumkin");
    const codeProblem = templateCodeProblem(t.code, t.familyId, all);
    if (codeProblem) throw new Error(codeProblem);
    const current = familyOf(t.familyId, all).find((x) => x.status === 'published' && x.id !== id);
    if (current && current.version > t.version) {
      throw new Error(`v${t.version} amaldagi v${current.version} dan eski — eski versiyani e'lon qilib bo'lmaydi`);
    }
    const errors = templatePrecheck(t, { templates: all, settings: db.getState().settings }).filter((i) => i.level === 'error');
    if (errors.length) throw new Error(`E'lon qilib bo'lmaydi: ${errors.length} ta xato — ${errors[0].message}`);
    const updates: Record<string, ReportTemplate> = { [id]: { ...t, status: 'published', publishedAt: nowIso(), updatedAt: nowIso() } };
    // faqat eskiroq e'lon qilingan versiya arxivga o'tadi
    for (const other of familyOf(t.familyId, all)) {
      if (other.id !== id && other.status === 'published' && other.version < t.version) {
        updates[other.id] = { ...other, status: 'archived' };
        markDirty('templates', other.id);
      }
    }
    db.setState((s) => ({ templates: { ...s.templates, ...updates } }));
    markDirty('templates', id);
    registerTemplates(Object.values(db.getState().templates));
  },

  /** Yangi versiya (qoralama). Oilada qoralama bo'lsa — yangisi yaratilmaydi, mavjudining id'si qaytadi. */
  newVersion(id: string): string {
    const all = allTemplates();
    const t = db.getState().templates[id];
    if (!t) throw new Error('Shablon topilmadi');
    const state = newVersionState(t, all);
    if (state.kind === 'open-draft') return state.draftId;
    if (state.kind === 'disabled') {
      if (t.status === 'draft') return t.id;
      throw new Error(state.reason);
    }
    const maxV = Math.max(...familyOf(t.familyId, all).map((x) => x.version));
    return templatesCore.create({ ...structuredClone(t), version: maxV + 1, familyId: t.familyId });
  },

  /** Nusxa — yangi oila, yangi (yagona) kod; o'z havolalari va qoida/avto-qoida kalitlari yangi kodga ko'chiriladi */
  duplicate(id: string, code: string, title: string): string {
    const t = db.getState().templates[id];
    if (!t) throw new Error('Shablon topilmadi');
    const problem = templateCodeProblem(code);
    if (problem) throw new Error(problem);
    const renamed = renameTemplateCode(structuredClone(t), code);
    return templatesCore.create({ ...renamed, title, version: 1, familyId: undefined, publishedAt: undefined });
  },

  archive(id: string) {
    const t = db.getState().templates[id];
    if (!t) return;
    if (t.status === 'draft') throw new Error("Qoralamani arxivlab bo'lmaydi — o'chiring");
    db.setState((s) => ({ templates: { ...s.templates, [id]: { ...t, status: 'archived', updatedAt: nowIso() } } }));
    markDirty('templates', id);
  },

  remove(id: string) {
    const t = db.getState().templates[id];
    if (!t) return;
    if (t.status !== 'draft') throw new Error("Faqat qoralamani o'chirish mumkin");
    db.setState((s) => {
      const next = { ...s.templates };
      delete next[id];
      const dirty = { ...s.dirty, templates: { ...s.dirty.templates } };
      delete dirty.templates[id];
      return { templates: next, dirty };
    });
  },
};

export const templatesApi = {
  create: syncCommand('templatesApi.create', templatesCore.create),
  /** yangi id qaytaradigan amallarning asinxron ko'rinishi: backend rejimida id serverdan keladi */
  createAsync: asyncCommand('templatesApi.create', templatesCore.create),
  newVersionAsync: asyncCommand('templatesApi.newVersion', templatesCore.newVersion),
  duplicateAsync: asyncCommand('templatesApi.duplicate', templatesCore.duplicate),
  save: syncCommand('templatesApi.save', templatesCore.save),
  publish: asyncCommand('templatesApi.publish', templatesCore.publish, 350),
  newVersion: syncCommand('templatesApi.newVersion', templatesCore.newVersion),
  duplicate: syncCommand('templatesApi.duplicate', templatesCore.duplicate),
  archive: syncCommand('templatesApi.archive', templatesCore.archive),
  remove: syncCommand('templatesApi.remove', templatesCore.remove),
};

/* ───────────────────────── Tashkilotlar ───────────────────────── */

const MODERATED: ModerationRequest['field'][] = ['name', 'shortName', 'type', 'parentId', 'profile.stir', 'profile.fullName'];

function getPath(o: Organization, path: string): unknown {
  return path.split('.').reduce<unknown>((acc, k) => (acc as Record<string, unknown> | undefined)?.[k], o);
}
function setPath<T extends object>(o: T, path: string, value: unknown): T {
  const [head, ...rest] = path.split('.');
  const cur = (o as Record<string, unknown>)[head];
  return { ...o, [head]: rest.length ? setPath((cur ?? {}) as object, rest.join('.'), value) : value } as T;
}

const orgsCore = {
  /** AKM profilini yangilaydi. Muhim maydonlar moderatsiyaga ketadi, qolganlari darhol saqlanadi. */
  updateProfile(orgId: string, patch: Record<string, unknown>, opts: { bypassModeration?: boolean } = {}) {
    let org = db.getState().orgs[orgId];
    if (!org) throw new Error('Tashkilot topilmadi');
    const a = actor();
    const pending: ModerationRequest[] = [];
    const history = [...org.history];
    for (const [path, value] of Object.entries(patch)) {
      const before = getPath(org, path);
      if (JSON.stringify(before) === JSON.stringify(value)) continue;
      if (!opts.bypassModeration && MODERATED.includes(path as ModerationRequest['field'])) {
        pending.push({ id: uid('mod'), orgId, field: path as ModerationRequest['field'], from: before, to: value, requestedBy: shortName(a.name), requestedAt: nowIso(), status: 'pending' });
        continue;
      }
      org = setPath(org, path, value);
      history.push({ id: uid('h'), at: nowIso(), by: shortName(a.name), field: path, from: before, to: value });
    }
    org = { ...org, history };
    db.setState((s) => ({ orgs: { ...s.orgs, [orgId]: org }, moderation: [...pending, ...s.moderation] }));
    markDirty('orgs', orgId);
    // J5 havolalari profil ijtimoiy tarmoqlaridan olinadi (dangasa generator uchun)
    const gen = db.getState().genOrgs[orgId];
    if (gen) db.setState((s) => ({ genOrgs: { ...s.genOrgs, [orgId]: { ...gen, social: { ...org.profile.social } } } }));
    for (const p of pending) {
      notify({ userRole: 'manager', kind: 'moderation_request', title: "Moderatsiya so'rovi", body: `${org.shortName}: ${p.field}`, href: '/manager/organizations?tab=moderation' });
    }
    return { pending: pending.length };
  },

  decideModeration(id: string, approve: boolean, note?: string) {
    const req = db.getState().moderation.find((m) => m.id === id);
    if (!req) return;
    const a = actor();
    if (approve) {
      let org = db.getState().orgs[req.orgId];
      org = setPath(org, req.field, req.to);
      org = { ...org, history: [...org.history, { id: uid('h'), at: nowIso(), by: shortName(a.name), field: req.field, from: req.from, to: req.to, note: 'Moderatsiya orqali tasdiqlandi' }] };
      db.setState((s) => ({ orgs: { ...s.orgs, [req.orgId]: org } }));
      markDirty('orgs', req.orgId);
    }
    db.setState((s) => ({
      moderation: s.moderation.map((m) => (m.id === id ? { ...m, status: approve ? 'approved' : 'rejected', decidedAt: nowIso(), decidedBy: shortName(a.name), note } : m)),
    }));
    notify({ userRole: 'akm', orgId: req.orgId, kind: 'profile_approved', title: approve ? "Profil o'zgarishi tasdiqlandi" : "Profil o'zgarishi rad etildi", body: `${req.field}: ${String(req.to)}`, href: '/akm/profile' });
  },

  create(o: Pick<Organization, 'name' | 'shortName' | 'type' | 'level' | 'parentId' | 'regionId'>): string {
    const id = uid('org');
    const org: Organization = {
      ...o,
      id,
      status: 'active',
      history: [{ id: uid('h'), at: nowIso(), by: shortName(actor().name), field: 'created', from: null, to: o.name }],
      profile: {
        fullName: o.name,
        director: { fullName: '', position: 'Direktor' },
        directorHistory: [],
        address: { region: db.getState().regions.find((r) => r.id === o.regionId)?.name ?? '', district: '', street: '' },
        contacts: { phones: [] },
        workingHours: [],
        photos: [],
        building: {},
        social: {},
        mobilePoints: [],
      },
    };
    db.setState((s) => ({ orgs: { ...s.orgs, [id]: org } }));
    markDirty('orgs', id);
    return id;
  },

  setStatus(orgId: string, status: Organization['status']) {
    const org = db.getState().orgs[orgId];
    if (!org) throw new Error('Tashkilot topilmadi');
    const next = { ...org, status, history: [...org.history, { id: uid('h'), at: nowIso(), by: shortName(actor().name), field: 'status', from: org.status, to: status }] };
    db.setState((s) => ({ orgs: { ...s.orgs, [orgId]: next } }));
    markDirty('orgs', orgId);
  },

  move(orgId: string, regionId: string) {
    const org = db.getState().orgs[orgId];
    if (!org) throw new Error('Tashkilot topilmadi');
    const parentId = `org-r-${regionId}`;
    const next = {
      ...org,
      regionId,
      parentId,
      history: [...org.history, { id: uid('h'), at: nowIso(), by: shortName(actor().name), field: 'regionId', from: org.regionId, to: regionId, note: 'Boshqa hududga ko\'chirildi' }],
    };
    db.setState((s) => ({ orgs: { ...s.orgs, [orgId]: next } }));
    markDirty('orgs', orgId);
  },
};

export const orgsApi = {
  updateProfile: asyncCommand('orgsApi.updateProfile', orgsCore.updateProfile, 300),
  decideModeration: asyncCommand('orgsApi.decideModeration', orgsCore.decideModeration, 200),
  create: asyncCommand('orgsApi.create', orgsCore.create, 250),
  setStatus: asyncCommand('orgsApi.setStatus', orgsCore.setStatus, 200),
  move: asyncCommand('orgsApi.move', orgsCore.move, 200),
};

/* ───────────────────────── Sozlamalar va bildirishnomalar ───────────────────────── */

export const settingsApi = {
  update: asyncCommand(
    'settingsApi.update',
    (next: ScoringSettings) => {
      db.setState({ settings: { ...next, updatedAt: nowIso() } });
      db.setState((s) => ({ dirty: { ...s.dirty, settings: true } }));
    },
    250,
  ),
};

/** Foydalanuvchiga tegishli bildirishnoma: rol mos, AKM uchun — faqat o'z tashkiloti (yoki umumiy) */
/** Bildirishnoma shu foydalanuvchiga tegishlimi — qoida services/visibility.ts da (server sinxronlash qamrovi bilan bir xil) */
export { isMyNotification } from './visibility';

export const notificationsApi = {
  markRead: syncCommand('notificationsApi.markRead', (id: string) => {
    db.setState((s) => ({ notifications: s.notifications.map((n) => (n.id === id && !n.read ? { ...n, read: true } : n)) }));
  }),
  /** Berilgan bildirishnomalarni o'qilgan deb belgilaydi (id'lar — serverga yuboriladi, shuning uchun filtr emas) */
  markAllRead: syncCommand('notificationsApi.markAllRead', (ids: string[]) => {
    const set = new Set(ids);
    db.setState((s) => ({ notifications: s.notifications.map((n) => (set.has(n.id) && !n.read ? { ...n, read: true } : n)) }));
  }),
};

export function cellValue(values: ValueGrid, row: string, col: string): CellValue {
  return values[row]?.[col] ?? null;
}

export function modelOf(t: ReportTemplate, dyn?: Record<string, RowNode[]>) {
  return getModel(t, dyn);
}
