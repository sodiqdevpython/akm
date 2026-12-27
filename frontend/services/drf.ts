// DRF backend ko'prigi (11-bosqich). `NEXT_PUBLIC_AKM_DRF=1` bo'lsa ilova haqiqiy backend (../backend, Django + DRF) bilan
// ishlaydi: brauzerning /drf/* so'rovlari Next.js orqali backendning /api/* yo'llariga proksilanadi (next.config.ts,
// AKM_DRF_URL).
//
//  • Do'kon (services/dbStore.ts) saqlanadi — sahifalar avvalgidek undan o'qiydi; lekin u demo dunyo bilan emas, backenddan
//    kelgan ma'lumot bilan to'ldiriladi (pullAll) va har ~20 soniyada yangilanadi (hisobotlar — `updatedAfter` bo'yicha).
//  • Amallar (services/api.ts dagi reportsApi / reviewApi / campaignsApi …) brauzerda bajarilmaydi: `run()` ularni REST
//    chaqiruvlariga aylantiradi, javobdan keyin tegishli yozuvlar do'konda yangilanadi. Server — yagona haqiqat manbai;
//    xato bo'lsa server xabari (o'zbekcha) Error sifatida qaytadi.
//  • Backend id'lari — butun son, frontend turlari — matn: chegarada String() / Number().
//  • Optimistik qulf: har yozuvning `version` i shu yerda saqlanadi va so'rovga qo'shiladi (409 → yangilash + xabar).
/* eslint-disable @typescript-eslint/no-explicit-any */

import { toast } from 'sonner';
import type { AppNotification, Campaign, ModerationRequest, Organization, Region, ReportTemplate, Role, ScoringSettings, User } from '@/types';
import { dbStore, emptyDirty } from './dbStore';
import { registerTemplates } from './mock/values';
import type { SubmissionRecord } from './mock/world';
import { clearEvaluationCache } from './evaluation';
import { clearStatsCache } from './stats';
import { setValidationEnabled } from './validationSwitch';
import { getFile, isDataUrl, isFileRef, dataUrlToBlob } from './fileStore';

export const DRF_ENABLED = process.env.NEXT_PUBLIC_AKM_DRF === '1';
const BASE = '/drf';
const POLL_MS = 20_000;

type J = Record<string, any>;

export interface DrfMe {
  user: Pick<User, 'id' | 'fullName' | 'login' | 'roles' | 'orgId' | 'position'>;
  role: Role | null;
}

export class DrfError extends Error {
  constructor(
    message: string,
    readonly status: number,
    readonly code: string,
    readonly body: J = {},
  ) {
    super(message);
    this.name = 'DrfError';
  }
}

/* ───────────── HTTP ───────────── */

let onExpired: (() => void) | null = null;
export function setSessionExpiredHandler(fn: (() => void) | null) {
  onExpired = fn;
}

function csrf(): string {
  return typeof document === 'undefined' ? '' : (document.cookie.match(/(?:^|; )akm_csrftoken=([^;]+)/)?.[1] ?? '');
}

async function http<T = J>(method: string, path: string, body?: unknown, opts: { background?: boolean; form?: FormData; quiet401?: boolean } = {}): Promise<T> {
  const headers: Record<string, string> = {};
  if (method !== 'GET') headers['X-CSRFToken'] = csrf();
  if (opts.background) headers['X-AKM-Background'] = '1';
  let payload: BodyInit | undefined;
  if (opts.form) payload = opts.form;
  else if (body !== undefined) {
    headers['content-type'] = 'application/json';
    payload = JSON.stringify(body);
  }
  let r: Response;
  try {
    r = await fetch(BASE + path, { method, headers, body: payload, cache: 'no-store', credentials: 'same-origin' });
  } catch {
    throw new DrfError("Server bilan aloqa yo'q — internetni tekshirib, qayta urinib ko'ring", 0, 'network');
  }
  if (r.status === 204) return undefined as T;
  const j = (await r.json().catch(() => ({}))) as J;
  if (!r.ok) {
    if (r.status === 401 && !opts.quiet401) onExpired?.();
    throw new DrfError(j.detail ?? `Server xatosi (${r.status})`, r.status, j.code ?? String(r.status), j);
  }
  return j as T;
}

const S = (v: unknown): string => (v === null || v === undefined ? '' : String(v));
const N = (v: unknown): number => Number(v);
const name = (p: J | null | undefined): string => p?.fullName ?? '';

/* ───────────── versiyalar (optimistik qulf) ───────────── */

const versions = { sub: new Map<string, number>(), tpl: new Map<string, number>(), org: new Map<string, number>(), camp: new Map<string, number>(), settings: 1 };
let me: DrfMe | null = null;
let lastSubUpdate = '';

/* ───────────── backend → frontend turlari ───────────── */

const DEFAULT_SCORE = { base: 100, deductions: [], emptyRequired: { count: 0, penalty: 0 }, blockers: 0, total: 100 };

function toSubmission(s: J): SubmissionRecord {
  const id = S(s.id);
  versions.sub.set(id, s.version);
  if (s.updatedAt > lastSubUpdate) lastSubUpdate = s.updatedAt;
  return {
    id,
    campaignId: S(s.campaignId),
    orgId: S(s.orgId),
    templateId: S(s.templateId),
    templateVersion: s.templateVersion,
    status: s.status,
    values: s.values ?? {},
    dynamicRows: s.dynamicRows && Object.keys(s.dynamicRows).length ? s.dynamicRows : undefined,
    comments: (s.comments ?? []).map((c: J) => ({ id: S(c.id), cell: c.cell, author: name(c.author), authorRole: c.authorRole || 'akm', text: c.text, at: c.at, kind: c.kind, resolved: c.resolved || undefined })),
    attachments: (s.attachments ?? []).map((a: J) => ({
      id: S(a.id),
      name: a.name,
      size: a.size,
      mime: a.mime,
      uploadedAt: a.uploadedAt,
      uploadedBy: name(a.uploadedBy),
      rowCode: a.rowCode ?? undefined,
      dataUrl: `${BASE}${String(a.url).replace(/^\/api/, '')}`,
    })),
    findings: s.findings ?? [],
    justifications: (s.justifications ?? []).map((j: J) => ({
      id: S(j.id),
      findingKey: j.findingKey,
      ruleId: j.ruleId,
      text: j.text,
      author: name(j.author),
      createdAt: j.createdAt,
      status: j.status,
      decidedAt: j.decidedAt ?? undefined,
      decidedBy: j.decidedBy ? name(j.decidedBy) : undefined,
      decisionNote: j.decisionNote ?? undefined,
      valueStamp: j.valueStamp ?? undefined,
    })),
    score: s.score ?? DEFAULT_SCORE,
    frozenScore: s.frozenScore ?? undefined,
    submittedAt: s.submittedAt ?? undefined,
    acceptedAt: s.acceptedAt ?? undefined,
    returnCount: s.returnCount ?? 0,
    lateDays: s.lateDays || undefined,
    history: (s.history ?? []).map((e: J) => ({ id: S(e.id), from: e.from, to: e.to, at: e.at, by: name(e.by) || 'Tizim', byRole: e.byRole || 'manager', note: e.note ?? undefined, cells: e.cells?.length ? e.cells : undefined, score: e.score ?? undefined })),
    versions: (s.versions ?? []).map((v: J) => ({ version: v.version, at: v.at, values: {}, score: v.score })),
    updatedAt: s.updatedAt,
  } as SubmissionRecord;
}

function toTemplate(t: J): ReportTemplate {
  const id = S(t.id);
  versions.tpl.set(id, t.revision);
  const { revision: _revision, ...rest } = t;
  void _revision;
  return { ...rest, id, familyId: S(t.familyId), unit: t.unit ?? undefined, sections: t.sections ?? undefined } as unknown as ReportTemplate;
}

function toCampaign(c: J): Campaign {
  const id = S(c.id);
  versions.camp.set(id, c.version);
  return {
    id,
    title: c.title,
    period: c.period,
    templateIds: (c.templateIds ?? []).map((t: J) => ({ templateId: S(t.templateId), version: t.version })),
    audience: { levels: c.audience?.levels ?? [], regionIds: (c.audience?.regionIds ?? []).map(S), orgIds: (c.audience?.orgIds ?? []).map(S) },
    opensAt: c.opensAt,
    deadline: c.deadline,
    reminders: c.reminders ?? [],
    latePolicy: c.latePolicy,
    status: c.status,
    extensions: (c.extensions ?? []).map((e: J) => ({ orgId: e.orgId === null ? null : S(e.orgId), deadline: e.deadline, reason: e.reason, at: e.at, by: name(e.by) })),
    createdAt: c.createdAt,
    createdBy: name(c.createdBy),
    publishedAt: c.publishedAt ?? undefined,
    closedAt: c.closedAt ?? undefined,
    scoringSnapshot: c.scoringSnapshot ?? undefined,
  };
}

function clean<T>(v: T): T {
  // backend bo'sh qiymatni null bilan beradi, frontend turlari — undefined (ixtiyoriy maydon)
  if (Array.isArray(v)) return v.map(clean) as unknown as T;
  if (v && typeof v === 'object') {
    const out: J = {};
    for (const [k, x] of Object.entries(v as J)) if (x !== null) out[k] = clean(x);
    return out as T;
  }
  return v;
}

function toOrg(o: J): Organization {
  const id = S(o.id);
  versions.org.set(id, o.version);
  const p = clean(o.profile ?? {}) as J;
  return {
    id,
    level: o.level,
    parentId: o.parentId === null || o.parentId === undefined ? null : S(o.parentId),
    name: o.name,
    shortName: o.shortName,
    type: o.type,
    regionId: S(o.regionId),
    status: o.status,
    history: [],
    profile: {
      fullName: p.fullName ?? o.name,
      ...p,
      director: { fullName: '', position: '', ...(p.director ?? {}) },
      directorHistory: p.directorHistory ?? [],
      address: { region: '', district: '', street: '', ...(p.address ?? {}) },
      contacts: { phones: [], ...(p.contacts ?? {}) },
      workingHours: p.workingHours ?? [],
      photos: (p.photos ?? []).map((x: J, i: number) => ({ ...x, id: S(x.id ?? i) })),
      building: p.building ?? {},
      social: p.social ?? {},
      mobilePoints: (p.mobilePoints ?? []).map((x: J, i: number) => ({ ...x, id: S(x.id ?? i) })),
    },
  } as Organization;
}

function toRegion(r: J): Region {
  return { id: S(r.id), name: r.name, shortName: r.shortName, population: r.population ?? 0, tile: r.tile ?? { x: 0, y: 0 } };
}

function toNotification(n: J): AppNotification {
  return { id: S(n.id), userRole: (me?.role ?? 'akm') as Role, orgId: n.orgId ? S(n.orgId) : undefined, kind: n.kind, title: n.title, body: n.body, at: n.at, read: n.read, href: n.href || undefined };
}

/** Backendda bitta so'rov — bir nechta maydon o'zgarishi; frontendda har maydon alohida yozuv (id: "<so'rov>:<tartib>") */
function toModeration(r: J): ModerationRequest[] {
  return (r.changes ?? []).map((c: J, i: number) => ({
    id: `${r.id}:${i}`,
    orgId: S(r.orgId),
    field: c.field,
    from: c.from,
    to: c.to,
    requestedBy: name(r.requestedBy),
    requestedAt: r.requestedAt,
    status: r.status === 'cancelled' ? 'rejected' : r.status,
    decidedAt: r.decidedAt ?? undefined,
    decidedBy: r.decidedBy ? name(r.decidedBy) : undefined,
    note: r.note || undefined,
  }));
}

function toSettings(s: J): ScoringSettings {
  versions.settings = s.version ?? versions.settings;
  const { version: _v, ...rest } = s;
  void _v;
  return rest as ScoringSettings;
}

/* ───────────── do'konni to'ldirish ───────────── */

const set = (patch: Partial<ReturnType<typeof dbStore.getState>>) => dbStore.setState(patch);

/**
 * Faqat haqiqatan o'zgargan qismlarni yozadi. Fon so'rovi (har ~20 s) bir xil ma'lumotni qaytarsa do'kon o'zgarmaydi —
 * aks holda har safar yangi obyekt sahifalardagi hisoblarni (natijalar, statistika) qaytadan boshlatib, ekran «o'chib-yonardi».
 */
function setChanged(patch: Partial<ReturnType<typeof dbStore.getState>>) {
  const cur = dbStore.getState() as unknown as Record<string, unknown>;
  const changed = Object.fromEntries(Object.entries(patch).filter(([k, v]) => JSON.stringify(cur[k]) !== JSON.stringify(v)));
  if (Object.keys(changed).length) set(changed as Partial<ReturnType<typeof dbStore.getState>>);
}

async function dump(query: string, background = false): Promise<J[]> {
  const out: J[] = [];
  let after = 0;
  for (let page = 0; page < 200; page++) {
    const j = await http('GET', `/submissions/dump?limit=500&after=${after}${query}`, undefined, { background });
    out.push(...(j.results ?? []));
    if (!j.nextAfter) break;
    after = j.nextAfter;
  }
  return out;
}

function putSubmissions(list: J[]) {
  if (!list.length) return;
  const next = { ...dbStore.getState().submissions };
  for (const s of list) next[S(s.id)] = toSubmission(s);
  set({ submissions: next });
}

export async function pullTemplates() {
  const j = await http('GET', '/templates?full=1');
  const list = (j.results ?? []).map(toTemplate) as ReportTemplate[];
  registerTemplates(list);
  set({ templates: Object.fromEntries(list.map((t) => [t.id, t])) });
}

export async function pullCampaigns(background = false) {
  const j = await http('GET', '/campaigns', undefined, { background });
  const list = (j.results ?? []).map(toCampaign) as Campaign[];
  setChanged({ campaigns: Object.fromEntries(list.map((c) => [c.id, c])) });
}

export async function pullOrgs() {
  const [orgs, regions, requests] = await Promise.all([http('GET', '/organizations'), http('GET', '/regions'), http('GET', '/organizations/profile-requests')]);
  const list = (orgs.results ?? []).map(toOrg) as Organization[];
  set({
    orgs: Object.fromEntries(list.map((o) => [o.id, o])),
    regions: (regions.results ?? []).map(toRegion),
    moderation: (requests.results ?? []).flatMap(toModeration),
  });
}

export async function pullSettings() {
  set({ settings: toSettings(await http('GET', '/settings/scoring')) });
}

/** Tizim sozlamalari: «Jadval tekshiruvi yoqilgan» (Django admin). O'zgarsa — baholash keshlari tozalanadi. */
export async function pullSystemSettings(background = false) {
  const j = await http('GET', '/settings/system', undefined, { background });
  if (setValidationEnabled(j.validationEnabled !== false)) {
    clearEvaluationCache();
    clearStatsCache();
    set({ now: new Date().toISOString() }); // sahifalar qayta hisoblansin
  }
}

export async function pullNotifications(background = false) {
  const j = await http('GET', '/notifications?limit=300', undefined, { background });
  setChanged({ notifications: (j.results ?? []).map(toNotification) });
}

async function pullSubmission(id: string) {
  putSubmissions([await http('GET', `/submissions/${N(id)}`)]);
}

async function pullCampaignSubmissions(campaignId: string) {
  putSubmissions(await dump(`&campaignId=${N(campaignId)}`));
}

/** Kirgandan keyin: butun ko'rinadigan ma'lumot (qamrov — serverda) */
export async function pullAll(current: DrfMe) {
  me = current;
  clear(false);
  const user: User = { ...current.user, orgId: current.user.orgId ?? '' } as User;
  const [subs] = await Promise.all([dump(''), pullTemplates(), pullCampaigns(), pullOrgs(), pullSettings(), pullNotifications(), pullSystemSettings()]);
  set({ submissions: Object.fromEntries(subs.map((s) => [S(s.id), toSubmission(s)])), users: [user], genOrgs: {}, now: new Date().toISOString() });
  startPolling();
}

/** Chiqish / sessiya tugashi: oldingi foydalanuvchi ma'lumoti xotirada qolmasin */
export function clear(dropUser = true) {
  if (dropUser) me = null;
  lastSubUpdate = '';
  versions.sub.clear();
  versions.tpl.clear();
  versions.org.clear();
  versions.camp.clear();
  clearEvaluationCache();
  clearStatsCache();
  dbStore.setState({ submissions: {}, templates: {}, campaigns: {}, orgs: {}, genOrgs: {}, notifications: [], moderation: [], regions: [], users: dropUser ? [] : dbStore.getState().users, dirty: emptyDirty() });
}

let polling = false;
let busy = 0;
async function poll() {
  if (!me?.role || busy || document.visibilityState !== 'visible') return;
  try {
    await pullNotifications(true);
    await pullCampaigns(true);
    await pullSystemSettings(true);
    if (lastSubUpdate) putSubmissions(await dump(`&updatedAfter=${encodeURIComponent(lastSubUpdate)}`, true));
  } catch {
    // tarmoq xatosi yoki sessiya tugagan (401 — onExpired) — keyingi safar
  }
}
function startPolling() {
  if (polling || typeof window === 'undefined') return;
  polling = true;
  setInterval(() => void poll(), POLL_MS);
  window.addEventListener('focus', () => void poll());
}

/* ───────────── sessiya ───────────── */

function toMe(j: J): DrfMe {
  const u = j.user ?? {};
  return { user: { id: S(u.id), fullName: u.fullName, login: u.login, roles: u.roles ?? [], orgId: u.orgId ? S(u.orgId) : '', position: u.position || undefined }, role: j.role ?? null };
}

/** Joriy sessiya (CSRF cookie'sini ham shu so'rov beradi). null — tizimga kirilmagan. */
export async function fetchMe(): Promise<DrfMe | null> {
  try {
    return toMe(await http('GET', '/auth/me', undefined, { quiet401: true }));
  } catch (e) {
    if (e instanceof DrfError && (e.status === 401 || e.status === 403)) return null;
    throw e;
  }
}

export async function login(loginName: string, password: string, remember = false): Promise<DrfMe> {
  if (!csrf()) await fetchMe().catch(() => null);
  return toMe(await http('POST', '/auth/login', { login: loginName, password, remember }, { quiet401: true }));
}

/** Shu tashkilotning shu turdagi oxirgi yuborilgan hisoboti (oldindan to'ldirish uchun) — faqat o'qish, hech narsa yozilmaydi */
/** Modul API'lari uchun (masalan `services/staff.ts`): JSON so'rov — xatoda `DrfError` */
export function drfJson<T = J>(method: 'GET' | 'POST' | 'PATCH' | 'PUT' | 'DELETE', path: string, body?: unknown): Promise<T> {
  return http<T>(method, path, body);
}

/** `multipart/form-data` so'rov (fayl yuklash) */
export function drfForm<T = J>(path: string, form: FormData): Promise<T> {
  return http<T>('POST', path, undefined, { form });
}

/** Brauzer to'g'ridan-to'g'ri ochadigan manzil (fayl yuklab olish, Excel) */
export function drfHref(path: string): string {
  return BASE + path;
}

export async function fetchPrefillSource(subId: string): Promise<J | null> {
  const j = await http('GET', `/submissions/${N(subId)}/prefill-source`);
  return j.source ?? null;
}

/** Tashkilot binosi ma'lumotlari: «Bino» shakli qiymatlari va savolnomalar (backend docs/org-building-spec.md) */
export async function fetchOrgBuilding(orgId: string): Promise<J> {
  return http('GET', `/organizations/${N(orgId)}/building`);
}

/** Boshqaruvchi tahriri; javob — fetchOrgBuilding dagi ko'rinish. Versiya eskirgan bo'lsa — DrfError `conflict` */
export async function updateOrgBuilding(orgId: string, body: unknown): Promise<J> {
  return http('PATCH', `/organizations/${N(orgId)}/building`, body);
}

/** Hudud va AKM pasportlari (backend docs/passport-spec.md) — turlari services/passports.ts da */
export async function fetchPassportRegions(): Promise<J> {
  return http('GET', '/passports/regions');
}

export async function fetchPassport(kind: string, id: string): Promise<J> {
  return http('GET', `/passports/${kind}s/${N(id)}`);
}

/** AKM: o'z tashkiloti ma'lumotlari to'g'riligini tasdiqlash (docs/passport-spec.md 4.1) */
export async function confirmOrganization(orgId: string): Promise<J> {
  return http('POST', `/organizations/${N(orgId)}/confirm`);
}

/** Versiya eskirgan bo'lsa — DrfError `conflict` */
export async function updatePassport(kind: string, id: string, body: unknown): Promise<J> {
  return http('PATCH', `/passports/${kind}s/${N(id)}`, body);
}

export async function chooseRole(role: Role): Promise<DrfMe> {
  await http('POST', '/auth/role', { role });
  const next = await fetchMe();
  if (!next) throw new DrfError('Sessiya topilmadi', 401, 'not_authenticated');
  return next;
}

export async function logout(): Promise<void> {
  try {
    await http('POST', '/auth/logout', {}, { quiet401: true });
  } catch {
    // tarmoq yo'q — cookie muddati baribir tugaydi
  }
  clear();
}

/* ───────────── amallar → REST ───────────── */

function nestPatch(patch: Record<string, unknown>): J {
  // {"profile.director.phone": "…", name: "…"} → {profile: {director: {phone: "…"}}, name: "…"}
  const out: J = {};
  for (const [path, value] of Object.entries(patch)) {
    const keys = path.split('.');
    let cur = out;
    keys.forEach((k, i) => {
      if (i === keys.length - 1) cur[k] = value;
      else cur = cur[k] ??= {};
    });
  }
  return out;
}

const TEMPLATE_KEYS = ['code', 'title', 'description', 'kind', 'periodicity', 'unit', 'appliesTo', 'columns', 'rows', 'rules', 'disabledCells', 'scoring', 'autoRuleOverrides', 'sections', 'note'] as const;
function templateBody(t: Partial<ReportTemplate>): J {
  const out: J = {};
  for (const k of TEMPLATE_KEYS) if ((t as J)[k] !== undefined) out[k] = (t as J)[k];
  return out;
}

function campaignBody(d: J): J {
  return {
    title: d.title,
    period: d.period,
    templateIds: (d.templateIds ?? []).map((t: J) => ({ templateId: N(t.templateId) })),
    audience: { levels: d.audience?.levels ?? [], regionIds: (d.audience?.regionIds ?? []).map(N), orgIds: (d.audience?.orgIds ?? []).map(N) },
    opensAt: d.opensAt,
    deadline: d.deadline,
    reminders: d.reminders,
    latePolicy: d.latePolicy,
  };
}

async function fileBlob(file: { name: string; mime: string; dataUrl?: string }): Promise<Blob> {
  if (isFileRef(file.dataUrl)) {
    const rec = await getFile(file.dataUrl);
    if (rec) return rec.blob;
  }
  if (isDataUrl(file.dataUrl)) return dataUrlToBlob(file.dataUrl);
  throw new Error('Fayl mazmuni topilmadi');
}

type Handler = (...args: any[]) => Promise<unknown>;

const HANDLERS: Record<string, Handler> = {
  /* ── hisobotlar (AKM) ── */
  'reportsApi.saveValues': async (id: string, values: J, dynamicRows?: J) => {
    const body: J = { version: versions.sub.get(id) ?? 1, values };
    if (dynamicRows !== undefined) body.dynamicRows = dynamicRows;
    putSubmissions([await http('PATCH', `/submissions/${N(id)}/values`, body)]);
  },
  'reportsApi.addComment': async (id: string, c: J) => {
    const path = c.kind === 'manager' ? `/submissions/${N(id)}/review/comment` : `/submissions/${N(id)}/comments`;
    const r = await http('POST', path, c.kind === 'manager' ? { cell: c.cell, text: c.text } : { cell: c.cell, text: c.text, kind: c.kind });
    await pullSubmission(id);
    return { id: S(r.id), cell: r.cell, author: name(r.author), authorRole: r.authorRole, text: r.text, at: r.at, kind: r.kind };
  },
  'reportsApi.resolveComment': async (id: string, commentId: string) => {
    await http('POST', `/submissions/${N(id)}/comments/${N(commentId)}/resolve`);
    await pullSubmission(id);
  },
  'reportsApi.addAttachment': async (id: string, file: J, rowCode?: string) => {
    const form = new FormData();
    form.append('file', await fileBlob(file as any), file.name);
    if (rowCode) form.append('rowCode', rowCode);
    const a = await http('POST', `/submissions/${N(id)}/attachments`, undefined, { form });
    await pullSubmission(id);
    return { id: S(a.id), name: a.name, size: a.size, mime: a.mime, uploadedAt: a.uploadedAt, uploadedBy: name(a.uploadedBy), rowCode: a.rowCode ?? undefined, dataUrl: `${BASE}${String(a.url).replace(/^\/api/, '')}` };
  },
  'reportsApi.removeAttachment': async (id: string, attId: string) => {
    await http('DELETE', `/submissions/${N(id)}/attachments/${N(attId)}`);
    await pullSubmission(id);
  },
  'reportsApi.justify': async (id: string, finding: J, text: string) => {
    await http('POST', `/submissions/${N(id)}/justifications`, { findingKey: finding.key, text });
    await pullSubmission(id);
  },
  'reportsApi.submit': async (ids: string[]) => {
    const j = await http('POST', '/submissions/submit', { ids: ids.map(N), confirm: true });
    putSubmissions(j.results ?? []);
  },

  /* ── ko'rib chiqish (boshqaruvchi) ── */
  'reviewApi.startReview': async (id: string) => putSubmissions([await http('POST', `/submissions/${N(id)}/review/start`)]),
  'reviewApi.decideJustification': async (id: string, jid: string, accept: boolean, note?: string) =>
    putSubmissions([await http('POST', `/submissions/${N(id)}/review/justifications/${N(jid)}`, { accept, note: note ?? '' })]),
  'reviewApi.accept': async (id: string, note?: string) => putSubmissions([await http('POST', `/submissions/${N(id)}/review/accept`, { note: note ?? '' })]),
  'reviewApi.bulkAccept': async (ids: string[]) => {
    const j = await http('POST', '/review/bulk-accept', { ids: ids.map(N) });
    await Promise.all((j.accepted ?? []).map((pk: number) => pullSubmission(S(pk))));
    return { accepted: (j.accepted ?? []).map(S), skipped: (j.skipped ?? []).map(S) };
  },
  'reviewApi.return': async (id: string, reason: string, cells: J[]) =>
    putSubmissions([await http('POST', `/submissions/${N(id)}/review/return`, { reason, cells: (cells ?? []).map((c) => ({ cell: c.cell, text: c.text })) })]),
  'reviewApi.commentCell': async (id: string, cell: string, text: string) => HANDLERS['reportsApi.addComment'](id, { cell, text, kind: 'manager' }),

  /* ── e'lonlar ── */
  'campaignsApi.create': async (d: J, publish: boolean) => {
    const c = await http('POST', '/campaigns', campaignBody(d));
    const id = S(c.id);
    if (publish) {
      await http('POST', `/campaigns/${c.id}/publish`, {});
      await pullCampaignSubmissions(id);
    }
    await pullCampaigns();
    return id;
  },
  'campaignsApi.update': async (id: string, d: J) => {
    await http('PATCH', `/campaigns/${N(id)}`, { version: versions.camp.get(id) ?? 1, ...campaignBody(d) });
    await pullCampaigns();
  },
  'campaignsApi.remove': async (id: string) => {
    await http('DELETE', `/campaigns/${N(id)}`);
    await pullCampaigns();
  },
  'campaignsApi.publish': async (id: string) => {
    await http('POST', `/campaigns/${N(id)}/publish`, {});
    await Promise.all([pullCampaigns(), pullCampaignSubmissions(id)]);
  },
  'campaignsApi.extend': async (id: string, orgId: string | null, deadline: string, reason: string) => {
    await http('POST', `/campaigns/${N(id)}/extend`, { orgId: orgId === null ? null : N(orgId), deadline, reason });
    await Promise.all([pullCampaigns(), pullCampaignSubmissions(id)]);
  },
  'campaignsApi.close': async (id: string, opts: J = {}) => {
    await http('POST', `/campaigns/${N(id)}/close`, { includeExtended: Boolean(opts?.includeExtended) });
    await Promise.all([pullCampaigns(), pullCampaignSubmissions(id)]);
  },
  'campaignsApi.remind': async (id: string, orgIds: string[]) => (await http('POST', `/campaigns/${N(id)}/remind`, { orgIds: orgIds.map(N) })).count,
  'campaignsApi.simulateResponses': async () => {
    throw new Error('Demo javoblar haqiqiy backend rejimida mavjud emas');
  },

  /* ── shakllar (konstruktor) ── */
  'templatesApi.create': async (partial: J) => {
    const t = await http('POST', '/templates', templateBody(partial));
    await pullTemplates();
    return S(t.id);
  },
  'templatesApi.save': async (t: ReportTemplate) => {
    await http('PATCH', `/templates/${N(t.id)}`, { revision: versions.tpl.get(t.id) ?? 1, ...templateBody(t) });
    await pullTemplates();
  },
  'templatesApi.publish': async (id: string) => {
    await http('POST', `/templates/${N(id)}/publish`, {});
    await pullTemplates();
  },
  'templatesApi.newVersion': async (id: string) => {
    const t = await http('POST', `/templates/${N(id)}/new-version`, {});
    await pullTemplates();
    return S(t.id);
  },
  'templatesApi.duplicate': async (id: string, code: string, title: string) => {
    const t = await http('POST', `/templates/${N(id)}/duplicate`, { code, title });
    await pullTemplates();
    return S(t.id);
  },
  'templatesApi.archive': async (id: string) => {
    await http('POST', `/templates/${N(id)}/archive`, {});
    await pullTemplates();
  },
  'templatesApi.remove': async (id: string) => {
    await http('DELETE', `/templates/${N(id)}`);
    await pullTemplates();
  },

  /* ── tashkilotlar ── */
  'orgsApi.updateProfile': async (orgId: string, patch: Record<string, unknown>) => {
    const r = await http('PATCH', `/organizations/${N(orgId)}`, { version: versions.org.get(orgId) ?? 1, ...nestPatch(patch) });
    await pullOrgs();
    return { pending: r.request ? (r.request.changes ?? []).length : 0 };
  },
  'orgsApi.decideModeration': async (id: string, approve: boolean, note?: string) => {
    await http('POST', `/organizations/profile-requests/${N(id.split(':')[0])}/decision`, { decision: approve ? 'approved' : 'rejected', note: note ?? '' });
    await pullOrgs();
  },
  'orgsApi.create': async (o: J) => {
    const r = await http('POST', '/organizations', { name: o.name, shortName: o.shortName, type: o.type, level: o.level, regionId: N(o.regionId), parentId: o.parentId ? N(o.parentId) : undefined });
    await pullOrgs();
    return S(r.id);
  },
  'orgsApi.setStatus': async (orgId: string, status: string) => {
    await http('POST', `/organizations/${N(orgId)}/${status === 'archived' ? 'archive' : 'activate'}`, {});
    await pullOrgs();
  },
  'orgsApi.move': async (orgId: string, regionId: string) => {
    await http('POST', `/organizations/${N(orgId)}/move`, { regionId: N(regionId) });
    await pullOrgs();
  },

  /* ── sozlamalar, bildirishnomalar ── */
  'settingsApi.update': async (next: J) => {
    const { updatedAt: _u, ...body } = next;
    void _u;
    set({ settings: toSettings(await http('PUT', '/settings/scoring', { version: versions.settings, ...body })) });
  },
  'notificationsApi.markRead': async (id: string) => {
    await http('POST', `/notifications/${N(id)}/read`);
  },
  'notificationsApi.markAllRead': async () => {
    await http('POST', '/notifications/read-all');
  },
  'system.syncDeadlineReminders': async () => undefined, // eslatmalarni server yuboradi (manage.py run_scheduler)
};

/** Amalni backendda bajaradi (services/api.ts → setRemoteExecutor). Xato — server xabari bilan Error. */
export async function run(command: string, args: unknown[]): Promise<unknown> {
  const handler = HANDLERS[command];
  if (!handler) throw new Error(`Bu amal backend rejimida qo'llab-quvvatlanmaydi: ${command}`);
  busy++;
  try {
    return await handler(...args);
  } catch (e) {
    if (e instanceof DrfError) {
      const first = (e.body.problems as J[] | undefined)?.map((p) => p.message).join('; ');
      if (e.code === 'conflict') {
        // boshqa oynada o'zgartirilgan — yangi holatni olib kelamiz
        void Promise.all([pullCampaigns(), pullOrgs(), pullTemplates(), pullSettings()]).catch(() => undefined);
        const id = typeof args[0] === 'string' ? args[0] : '';
        if (command.startsWith('reportsApi.') && id) void pullSubmission(id).catch(() => undefined);
      }
      throw new Error(first || e.message);
    }
    throw e;
  } finally {
    busy--;
  }
}

/** Sinxron amallar (shablonni saqlash, bildirishnomani o'qildi qilish): do'konda darhol bajarilgan, serverga fonda */
export function runInBackground(command: string, args: unknown[]) {
  run(command, args).catch((e: Error) => {
    toast.error(e.message, { duration: 8000 });
    if (command.startsWith('templatesApi.')) void pullTemplates().catch(() => undefined);
  });
}
