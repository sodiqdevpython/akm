// O'qish qamrovi (server): /api/sync va amal javoblari rol bo'yicha filtrlanadi, /api/akm/results — hudud xulosasi
// (qiymatlarsiz), /api/admin/reset-demo — ruxsatlar, yangi davr va qayta sinxronlash. Baza — xotiradagi PGlite.
import { afterEach, beforeAll, describe, expect, it } from 'vitest';
import { sql } from 'drizzle-orm';
import { getDb, resetDbForTests, rows } from './db';
import { __resetWorldForTests, readMeta, syncFromDb } from './world';
import { __resetLoginLimitsForTests } from './auth';
import { __clearResultsCacheForTests } from './results';
import { POST as loginPOST } from '@/app/api/auth/login/route';
import { GET as meGET } from '@/app/api/auth/me/route';
import { POST as commandsPOST } from '@/app/api/commands/route';
import { GET as syncGET } from '@/app/api/sync/route';
import { GET as resultsGET } from '@/app/api/akm/results/route';
import { POST as resetPOST } from '@/app/api/admin/reset-demo/route';
import { dbStore, sourceFrom } from '@/services/dbStore';
import { orgCampaignResult } from '@/services/evaluation';
import { CURRENT_CAMPAIGN_ID, KOSONSOY_ID, SAMPLE_ORG_ID } from '@/services/mock/world';
import { newSeed } from '@/services/commandContext';
import { isMyNotification } from '@/services/visibility';
import type { RegionCampaignResults } from '@/services/regionResults';
import type { AppNotification, Campaign, ModerationRequest, Organization } from '@/types';

const BASE = 'http://localhost:3000';
const K_J1 = `sub-${CURRENT_CAMPAIGN_ID}-${KOSONSOY_ID}-J1`;
const S_J2 = `sub-${CURRENT_CAMPAIGN_ID}-${SAMPLE_ORG_ID}-J2`;
const FOREIGN_ORG = 'org-d-fa-03';

type Ch = { kind: string; id: string; data: unknown };

function req(path: string, init: { method?: string; body?: unknown; cookie?: string } = {}) {
  const headers: Record<string, string> = { 'content-type': 'application/json', host: 'localhost:3000' };
  if (init.cookie) headers.cookie = init.cookie;
  return new Request(`${BASE}${path}`, { method: init.method ?? 'GET', headers, body: init.body === undefined ? undefined : JSON.stringify(init.body) });
}

async function login(username: string): Promise<string> {
  const res = await loginPOST(req('/api/auth/login', { method: 'POST', body: { username, password: 'demo1234', code: '123456' } }));
  expect(res.status).toBe(200);
  return (res.headers.get('set-cookie') ?? '').split(';')[0];
}

async function command(cookie: string, name: string, args: unknown[], baseVersion = 0) {
  const res = await commandsPOST(req('/api/commands', { method: 'POST', cookie, body: { name, args, seed: newSeed(), baseVersion } }));
  return { status: res.status, body: (await res.json()) as { ok: boolean; version: number; changes: Ch[]; error?: string } };
}

async function sync(cookie: string, since = 0) {
  const res = await syncGET(req(`/api/sync?since=${since}`, { cookie }));
  expect(res.status).toBe(200);
  return (await res.json()) as { version: number; epoch: string; changes: Ch[]; scope: { orgId: string; orgIds: string[] } | null };
}

const orgOfSub = (c: Ch) => (c.data as { orgId: string }).orgId;

let manager = '';
let kosonsoy = '';
let namangan = '';
let leader = '';
let foreignSub = '';
let foreignNote = '';

beforeAll(async () => {
  await resetDbForTests();
  __resetWorldForTests();
  __resetLoginLimitsForTests();
  manager = await login('boshqaruvchi');
  kosonsoy = await login('kosonsoy');
  namangan = await login('namangan');
  leader = await login('rahbar');

  // turli tashkilotlar bo'yicha o'zgarishlar
  expect((await command(kosonsoy, 'reportsApi.saveValues', [K_J1, { '1': { posts: 11 } }])).status).toBe(200);
  expect((await command(namangan, 'reportsApi.saveValues', [S_J2, { '1.1': { jami: 5 } }])).status).toBe(200);
  // boshqa viloyatdagi tashkilot: profil (direktor telefoni), alohida muddat, moderatsiya qarori, hisobot qabul qilish
  expect((await command(manager, 'orgsApi.updateProfile', [FOREIGN_ORG, { 'profile.director.phone': '+998 (73) 999-11-22' }, { bypassModeration: true }])).status).toBe(200);
  const c = dbStore.getState().campaigns[CURRENT_CAMPAIGN_ID];
  expect((await command(manager, 'campaignsApi.extend', [CURRENT_CAMPAIGN_ID, FOREIGN_ORG, '2099-01-01T18:00:00+05:00', 'Maxfiy sabab'])).status).toBe(200);
  expect(c.id).toBe(CURRENT_CAMPAIGN_ID);
  expect((await command(manager, 'orgsApi.decideModeration', ['mod-2', true])).status).toBe(200);
  const candidates = Object.values(dbStore.getState().submissions).filter((s) => s.campaignId === CURRENT_CAMPAIGN_ID && s.orgId.startsWith('org-d-fa') && ['submitted', 'in_review'].includes(s.status));
  for (const s of candidates) {
    const r = await command(manager, 'reviewApi.accept', [s.id]);
    if (r.status === 200 && r.body.changes.some((x) => x.kind === 'submission' && x.id === s.id)) {
      foreignSub = s.id;
      foreignNote = r.body.changes.find((x) => x.kind === 'notification')?.id ?? '';
      break;
    }
  }
  expect(foreignSub).not.toBe('');
  expect(foreignNote).not.toBe('');
}, 120_000);

describe("sinxronlash qamrovi", () => {
  it("tuman AKM: faqat o'z hisobotlari, bildirishnomalari va moderatsiyasi; boshqa tashkilotlar — tahrir qilingan", async () => {
    const s = await sync(kosonsoy);
    expect(s.scope).toEqual({ orgId: KOSONSOY_ID, orgIds: [KOSONSOY_ID] });
    const subs = s.changes.filter((c) => c.kind === 'submission');
    expect(subs.some((c) => c.id === K_J1)).toBe(true);
    expect(subs.every((c) => orgOfSub(c) === KOSONSOY_ID)).toBe(true);
    expect(s.changes.some((c) => c.id === S_J2 || c.id === foreignSub)).toBe(false);
    for (const c of s.changes.filter((x) => x.kind === 'notification')) expect(isMyNotification(c.data as AppNotification, 'akm', KOSONSOY_ID)).toBe(true);
    expect(s.changes.some((c) => c.id === foreignNote)).toBe(false);
    for (const c of s.changes.filter((x) => x.kind === 'moderation')) expect((c.data as ModerationRequest).orgId).toBe(KOSONSOY_ID);
    expect(s.changes.some((c) => c.kind === 'moderation' && c.id === 'mod-2')).toBe(false);
    expect(s.changes.some((c) => c.kind === 'genOrg' && c.id !== KOSONSOY_ID)).toBe(false);
    // boshqa tashkilot profili: nom bor, direktor telefoni yo'q
    const org = s.changes.find((c) => c.kind === 'org' && c.id === FOREIGN_ORG)!.data as Organization;
    expect(org.name).toBeTruthy();
    expect(JSON.stringify(org)).not.toContain('999-11-22');
    // e'lon: boshqa tashkilotga berilgan muddat va sababi yo'q
    const camp = s.changes.find((c) => c.kind === 'campaign' && c.id === CURRENT_CAMPAIGN_ID)!.data as Campaign;
    expect(camp.extensions.some((e) => e.orgId === FOREIGN_ORG)).toBe(false);
    expect(JSON.stringify(s.changes)).not.toContain('Maxfiy sabab');
    // versiya global (qamrovdan tashqaridagi yozuvlar shunchaki tushirib qoldiriladi)
    expect(s.version).toBe((await readMeta()).version);
  });

  it("viloyat AKM: o'zi + o'z tumanlari (Kosonsoy), boshqa viloyat — yo'q", async () => {
    const s = await sync(namangan);
    expect(s.scope?.orgIds).toContain(KOSONSOY_ID);
    expect(s.scope?.orgIds).toContain(SAMPLE_ORG_ID);
    const subs = s.changes.filter((c) => c.kind === 'submission');
    expect(subs.some((c) => c.id === K_J1)).toBe(true);
    expect(subs.some((c) => c.id === S_J2)).toBe(true);
    expect(subs.every((c) => s.scope!.orgIds.includes(orgOfSub(c)))).toBe(true);
    expect(s.changes.some((c) => c.id === foreignSub || c.id === foreignNote || c.id === 'mod-2')).toBe(false);
    // tuman bildirishnomalari (Kosonsoy) viloyat AKMga kelmaydi — faqat o'ziniki
    for (const c of s.changes.filter((x) => x.kind === 'notification')) expect(isMyNotification(c.data as AppNotification, 'akm', SAMPLE_ORG_ID)).toBe(true);
  });

  it('boshqaruvchi va rahbar — hammasi (qamrov yo\'q)', async () => {
    for (const cookie of [manager, leader]) {
      const s = await sync(cookie);
      expect(s.scope).toBeNull();
      for (const id of [K_J1, S_J2, foreignSub, foreignNote, 'mod-2']) expect(s.changes.some((c) => c.id === id)).toBe(true);
      const org = s.changes.find((c) => c.kind === 'org' && c.id === FOREIGN_ORG)!.data as Organization;
      expect(org.profile.director.phone).toBe('+998 (73) 999-11-22');
    }
  });

  it("qisman sinxronlash ham filtrlanadi", async () => {
    const meta = await readMeta();
    expect((await command(manager, 'orgsApi.updateProfile', [FOREIGN_ORG, { 'profile.contacts.email': 'maxfiy@akm.uz' }, { bypassModeration: true }])).status).toBe(200);
    const s = await sync(kosonsoy, meta.version);
    expect(s.version).toBe(meta.version + 1);
    expect(s.changes).toHaveLength(1);
    expect(JSON.stringify(s.changes)).not.toContain('maxfiy@akm.uz');
  });
});

describe('amal javoblari qamrovi', () => {
  it("AKM amali javobidagi (baseVersion'dan keyingi) o'zgarishlar — faqat qamrovda", async () => {
    const r = await command(kosonsoy, 'reportsApi.saveValues', [K_J1, { '1': { posts: 12 } }], 0);
    expect(r.status).toBe(200);
    expect(r.body.changes.some((c) => c.id === K_J1)).toBe(true);
    expect(r.body.changes.some((c) => [S_J2, foreignSub, foreignNote, 'mod-2'].includes(c.id))).toBe(false);
    expect(r.body.changes.filter((c) => c.kind === 'submission').every((c) => orgOfSub(c) === KOSONSOY_ID)).toBe(true);
    expect(JSON.stringify(r.body.changes)).not.toContain('999-11-22');
    // AKM amali boshqaruvchiga bildirishnoma yaratsa ham, AKM javobida u yo'q
    const sub = await command(kosonsoy, 'reportsApi.addComment', [K_J1, { cell: '1/posts', text: 'izoh', kind: 'akm' }], r.body.version);
    expect(sub.status).toBe(200);
    expect(sub.body.changes.some((c) => c.kind === 'notification' && (c.data as AppNotification).userRole !== 'akm')).toBe(false);
  });

  it("boshqaruvchi amali javobi — to'liq", async () => {
    const r = await command(manager, 'notificationsApi.markRead', ['m1'], 0);
    expect(r.status).toBe(200);
    expect(r.body.changes.some((c) => c.id === S_J2)).toBe(true);
  });
});

describe('/api/akm/results', () => {
  afterEach(() => __clearResultsCacheForTests());

  it("hudud bo'yicha xulosa: faqat o'z viloyati, qiymatlarsiz; o'rin lokal hisob bilan bir xil", async () => {
    const res = await resultsGET(req(`/api/akm/results?campaigns=${CURRENT_CAMPAIGN_ID},cmp-2026-q2`, { cookie: kosonsoy }));
    expect(res.status).toBe(200);
    const text = await res.text();
    const body = JSON.parse(text) as { regionId: string; results: Record<string, RegionCampaignResults> };
    expect(body.regionId).toBe('nm');
    expect(text).not.toMatch(/"values"|"comments"|"attachments"|"justifications"|"history"/);
    const state = dbStore.getState();
    const regionIds = Object.values(state.orgs).filter((o) => o.regionId === 'nm' && o.level !== 'national' && o.status === 'active').map((o) => o.id);
    for (const cid of [CURRENT_CAMPAIGN_ID, 'cmp-2026-q2']) {
      const r = body.results[cid];
      expect(r.orgs.length).toBe(regionIds.length);
      expect(r.orgs.every((o) => state.orgs[o.orgId].regionId === 'nm')).toBe(true);
      // UI'dagi (lokal rejim) hisob bilan solishtirish
      const src = sourceFrom(state);
      const all = regionIds.map((id) => orgCampaignResult(src, cid, id)).filter((x) => x?.score);
      all.sort((a, b) => b!.score!.total - a!.score!.total);
      const i = all.findIndex((x) => x!.orgId === KOSONSOY_ID);
      const mine = r.orgs.find((o) => o.orgId === KOSONSOY_ID)!;
      expect(mine.rank).toBe(i >= 0 ? i + 1 : null);
      expect(r.ranked).toBe(all.length);
      expect(r.avg).toBeCloseTo(all.reduce((a, x) => a + x!.score!.total, 0) / all.length, 6);
      expect(mine.total).toBeGreaterThan(0);
      expect(Object.values(mine.statusCounts).reduce((a, n) => a + (n ?? 0), 0)).toBe(mine.total);
    }
  });

  it('ruxsatlar va argumentlar', async () => {
    expect((await resultsGET(req(`/api/akm/results?campaigns=${CURRENT_CAMPAIGN_ID}`, { cookie: manager }))).status).toBe(403);
    expect((await resultsGET(req(`/api/akm/results?campaigns=${CURRENT_CAMPAIGN_ID}`))).status).toBe(401);
    expect((await resultsGET(req('/api/akm/results', { cookie: kosonsoy }))).status).toBe(400);
    const unknown = await resultsGET(req('/api/akm/results?campaigns=cmp-yoq', { cookie: kosonsoy }));
    expect(((await unknown.json()) as { results: Record<string, unknown> }).results['cmp-yoq']).toBeNull();
  });
});

describe('/api/admin/reset-demo', () => {
  it("faqat boshqaruvchi va faqat demo rejimida", async () => {
    expect((await resetPOST(req('/api/admin/reset-demo', { method: 'POST', cookie: kosonsoy }))).status).toBe(403);
    expect((await resetPOST(req('/api/admin/reset-demo', { method: 'POST', cookie: leader }))).status).toBe(403);
    expect((await resetPOST(req('/api/admin/reset-demo', { method: 'POST' }))).status).toBe(401);
    const prev = process.env.NEXT_PUBLIC_DEMO;
    process.env.NEXT_PUBLIC_DEMO = '0';
    try {
      expect((await resetPOST(req('/api/admin/reset-demo', { method: 'POST', cookie: manager }))).status).toBe(403);
    } finally {
      if (prev === undefined) delete process.env.NEXT_PUBLIC_DEMO;
      else process.env.NEXT_PUBLIC_DEMO = prev;
    }
  });

  it("yozuvlar o'chadi, davr yangilanadi, versiya +1, boshqa sessiyalar yopiladi, audit saqlanadi", async () => {
    const before = await readMeta();
    const managerSync = await sync(manager);
    const { db } = await getDb();
    const [auditBefore] = await rows<{ n: number }>(db, sql`SELECT count(*)::int AS n FROM audit_log`);
    const res = await resetPOST(req('/api/admin/reset-demo', { method: 'POST', cookie: manager }));
    expect(res.status).toBe(200);
    const body = (await res.json()) as { version: number; epoch: string };
    const after = await readMeta();
    expect(after.version).toBe(before.version + 1);
    expect(body.version).toBe(after.version);
    expect(after.epochMs).toBeGreaterThan(before.epochMs);
    const [rec] = await rows<{ n: number }>(db, sql`SELECT count(*)::int AS n FROM records`);
    expect(rec.n).toBe(0);
    const audit = await rows<{ command: string; n: number }>(db, sql`SELECT command, (SELECT count(*)::int FROM audit_log) AS n FROM audit_log ORDER BY id DESC LIMIT 1`);
    expect(audit[0].command).toBe('admin.resetDemo');
    expect(audit[0].n).toBe(auditBefore.n + 1);
    // chaqiruvchi sessiyasi qoladi, boshqalari yopiladi
    expect((await meGET(req('/api/auth/me', { cookie: manager }))).status).toBe(200);
    expect((await meGET(req('/api/auth/me', { cookie: kosonsoy }))).status).toBe(401);
    expect((await meGET(req('/api/auth/me', { cookie: leader }))).status).toBe(401);
    // mijoz: eski versiyadan so'rasa — yangi davr (to'liq qayta sinxronlash), o'zgarishlar yo'q
    const s = await sync(manager, managerSync.version);
    expect(s.epoch).not.toBe(managerSync.epoch);
    expect(s.epoch).toBe(body.epoch);
    expect(s.changes).toHaveLength(0);
    // server dunyosi yangi davrdan qayta quriladi: foydalanuvchi o'zgarishlari yo'q
    await syncFromDb();
    expect(dbStore.getState().submissions[K_J1].values).toEqual({});
    expect(dbStore.getState().campaigns[CURRENT_CAMPAIGN_ID].extensions).toEqual([]);
    // yangi davrda amallar ishlaydi
    kosonsoy = await login('kosonsoy');
    const r = await command(kosonsoy, 'reportsApi.saveValues', [K_J1, { '1': { posts: 3 } }], after.version);
    expect(r.status).toBe(200);
    expect(r.body.version).toBe(after.version + 1);
  });
});
