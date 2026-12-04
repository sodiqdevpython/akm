// Backend (3a): ruxsatlar, amallar oqimi (route handler'lar orqali), optimistik versiya to'qnashuvi, audit,
// sessiya hayot sikli va sinxronlash. Baza — xotiradagi PGlite (NODE_ENV=test).
import { beforeAll, beforeEach, describe, expect, it } from 'vitest';
import { sql } from 'drizzle-orm';
import { getDb, resetDbForTests, rows } from './db';
import { __resetWorldForTests, readMeta, syncFromDb } from './world';
import { __setBeforeCommitHook } from './commands';
import { __resetLoginLimitsForTests } from './auth';
import { checkPolicy } from './policy';
import { POST as loginPOST } from '@/app/api/auth/login/route';
import { POST as rolePOST } from '@/app/api/auth/role/route';
import { POST as logoutPOST } from '@/app/api/auth/logout/route';
import { GET as meGET } from '@/app/api/auth/me/route';
import { POST as commandsPOST } from '@/app/api/commands/route';
import { GET as syncGET } from '@/app/api/sync/route';
import { GET as healthGET } from '@/app/api/health/route';
import { dbStore } from '@/services/dbStore';
import { CURRENT_CAMPAIGN_ID, KOSONSOY_ID, SAMPLE_ORG_ID } from '@/services/mock/world';
import { newSeed } from '@/services/commandContext';
import type { CampaignDraft } from '@/services/api';

const BASE = 'http://localhost:3000';
const J1 = `sub-${CURRENT_CAMPAIGN_ID}-${KOSONSOY_ID}-J1`;
const J9 = `sub-${CURRENT_CAMPAIGN_ID}-${KOSONSOY_ID}-J9`;
const SAMPLE_J10 = `sub-${CURRENT_CAMPAIGN_ID}-${SAMPLE_ORG_ID}-J10`;

function req(path: string, init: { method?: string; body?: unknown; cookie?: string; headers?: Record<string, string> } = {}) {
  const headers: Record<string, string> = { 'content-type': 'application/json', host: 'localhost:3000', ...(init.headers ?? {}) };
  if (init.cookie) headers.cookie = init.cookie;
  return new Request(`${BASE}${path}`, { method: init.method ?? 'GET', headers, body: init.body === undefined ? undefined : JSON.stringify(init.body) });
}

function cookieFrom(res: Response): string {
  const set = res.headers.get('set-cookie') ?? '';
  return set.split(';')[0];
}

async function login(username: string): Promise<string> {
  const res = await loginPOST(req('/api/auth/login', { method: 'POST', body: { username, password: 'demo1234', code: '123456' } }));
  expect(res.status).toBe(200);
  return cookieFrom(res);
}

let baseVersion = 0;
async function command(cookie: string, name: string, args: unknown[], seed = newSeed()) {
  const res = await commandsPOST(req('/api/commands', { method: 'POST', cookie, body: { name, args, seed, baseVersion } }));
  const body = (await res.json()) as { ok: boolean; version: number; changes: { kind: string; id: string; data: unknown }[]; result: unknown; error?: string; duplicate?: boolean };
  if (body.ok) baseVersion = body.version;
  return { status: res.status, body };
}

async function auditRows() {
  const { db } = await getDb();
  return rows<{ command: string; ok: boolean; error: string | null; user_id: string | null; command_id: string | null }>(db, sql`SELECT command, ok, error, user_id, command_id FROM audit_log ORDER BY id`);
}

let manager = '';
let kosonsoy = '';
let namangan = '';
let leader = '';

beforeAll(async () => {
  await resetDbForTests();
  __resetWorldForTests();
  __resetLoginLimitsForTests();
  manager = await login('boshqaruvchi');
  kosonsoy = await login('kosonsoy');
  namangan = await login('namangan');
  leader = await login('rahbar');
}, 60_000);

beforeEach(() => {
  __setBeforeCommitHook(null);
});

describe('health', () => {
  it('backend yoqiq va davr (epoch) qaytaradi', async () => {
    const res = await healthGET();
    const body = (await res.json()) as { backend: boolean; epoch: string };
    expect(body.backend).toBe(true);
    expect(Number.isNaN(Date.parse(body.epoch))).toBe(false);
  });
});

describe('ruxsatlar (policy)', () => {
  it("AKM hisobotni qabul qila olmaydi va qaytara olmaydi (403)", async () => {
    const a = await command(kosonsoy, 'reviewApi.accept', [J9]);
    expect(a.status).toBe(403);
    const r = await command(kosonsoy, 'reviewApi.return', [J9, 'sabab', []]);
    expect(r.status).toBe(403);
  });

  it("AKM boshqa tashkilot hisobotini o'zgartira olmaydi", async () => {
    const r = await command(kosonsoy, 'reportsApi.saveValues', [SAMPLE_J10, {}]);
    expect(r.status).toBe(403);
    expect(r.body.error).toMatch(/tashkilotingizga tegishli emas/);
  });

  it("AKM moderatsiyani chetlab o'ta olmaydi va xavfli maydonni yamay olmaydi", async () => {
    const a = await command(kosonsoy, 'orgsApi.updateProfile', [KOSONSOY_ID, { 'profile.building.seats': 10 }, { bypassModeration: true }]);
    expect(a.status).toBe(403);
    const b = await command(kosonsoy, 'orgsApi.updateProfile', [KOSONSOY_ID, { status: 'archived' }]);
    expect(b.status).toBe(403);
    const c = await command(kosonsoy, 'orgsApi.updateProfile', [SAMPLE_ORG_ID, { 'profile.building.seats': 10 }]);
    expect(c.status).toBe(403);
  });

  it("rahbar faqat o'qiydi", async () => {
    const r = await command(leader, 'campaignsApi.remind', [CURRENT_CAMPAIGN_ID, [KOSONSOY_ID]]);
    expect(r.status).toBe(403);
  });

  it("noma'lum amal rad etiladi", async () => {
    const r = await command(manager, 'evil.dropTables', []);
    expect(r.status).toBe(400);
    expect(r.body.error).toMatch(/Noma'lum amal/);
    // prototip nomlari ham
    expect(checkPolicy({ userId: 'u-manager', role: 'manager', orgId: null }, 'constructor', [], dbStore.getState()).ok).toBe(false);
  });

  it("noto'g'ri argumentlar 400", async () => {
    const r = await command(manager, 'reviewApi.accept', [123]);
    expect(r.status).toBe(400);
  });
});

describe('amallar oqimi', () => {
  it("AKM o'z hisobotini saqlaydi → versiya oshadi, o'zgarish qaytadi va sinxronlashda ko'rinadi", async () => {
    const before = await readMeta();
    const values = { '1': { posts: 42 } };
    const r = await command(kosonsoy, 'reportsApi.saveValues', [J1, values]);
    expect(r.status).toBe(200);
    expect(r.body.version).toBe(before.version + 1);
    const ch = r.body.changes.find((c) => c.kind === 'submission' && c.id === J1);
    expect(ch).toBeTruthy();
    expect((ch!.data as { values: Record<string, Record<string, unknown>> }).values['1'].posts).toBe(42);

    // boshqaruvchi sinxronlashda oladi
    const s = await syncGET(req(`/api/sync?since=${before.version}`, { cookie: manager }));
    const body = (await s.json()) as { version: number; changes: { kind: string; id: string }[] };
    expect(body.version).toBe(r.body.version);
    expect(body.changes.some((c) => c.kind === 'submission' && c.id === J1)).toBe(true);
  });

  it("mijoz yaratgan id serverdagi bilan bir xil (seed)", async () => {
    const h1 = dbStore.getState().campaigns[CURRENT_CAMPAIGN_ID];
    const draft: CampaignDraft = {
      title: 'Test e\'loni',
      period: '2031-Q1',
      templateIds: h1.templateIds.slice(0, 2),
      audience: { levels: ['district'], regionIds: ['nm'] },
      opensAt: '2031-04-01T09:00:00+05:00',
      deadline: '2031-04-10T18:00:00+05:00',
      reminders: [3, 1],
      latePolicy: h1.latePolicy,
    };
    const seed = newSeed();
    const r = await command(manager, 'campaignsApi.create', [draft, false], seed);
    expect(r.status).toBe(200);
    expect(r.body.result).toBe(`cmp-${seed}-0`);
    expect(dbStore.getState().campaigns[`cmp-${seed}-0`]?.status).toBe('draft');
    // takroriy yuborish (javob yo'qolgan) — qayta bajarilmaydi
    const again = await command(manager, 'campaignsApi.create', [draft, false], seed);
    expect(again.status).toBe(200);
    expect(again.body.duplicate).toBe(true);
    // qoralamani o'chirish → tombstone
    const del = await command(manager, 'campaignsApi.remove', [`cmp-${seed}-0`]);
    expect(del.status).toBe(200);
    expect(del.body.changes.find((c) => c.id === `cmp-${seed}-0`)?.data).toBeNull();
  });

  it("amal xatosi (biznes qoidasi) 400 bilan qaytadi va holat o'zgarmaydi", async () => {
    const before = dbStore.getState().submissions[J9];
    // J9 yuborilgan — AKM qayta yubora olmaydi
    const r = await command(kosonsoy, 'reportsApi.submit', [[J9]]);
    expect(r.status).toBe(400);
    expect(r.body.error).toMatch(/allaqachon yuborilgan/);
    expect(dbStore.getState().submissions[J9]).toBe(before);
  });

  it('boshqaruvchi qabul qiladi; AKMga bildirishnoma yaratiladi', async () => {
    const r = await command(manager, 'reviewApi.accept', [J9]);
    expect(r.status).toBe(200);
    expect(r.body.changes.some((c) => c.kind === 'submission' && c.id === J9)).toBe(true);
    const note = r.body.changes.find((c) => c.kind === 'notification');
    expect((note?.data as { orgId?: string }).orgId).toBe(KOSONSOY_ID);
    // AKM o'z bildirishnomasini o'qiydi, boshqasinikini — yo'q
    const own = await command(kosonsoy, 'notificationsApi.markRead', [note!.id]);
    expect(own.status).toBe(200);
    const foreign = await command(namangan, 'notificationsApi.markRead', [note!.id]);
    expect(foreign.status).toBe(403);
  });
});

describe('optimistik versiya', () => {
  it("boshqa nusxa yozgan bo'lsa — yangilab, qayta urinadi", async () => {
    let bumped = 0;
    __setBeforeCommitHook(async () => {
      if (bumped++) return;
      // boshqa server nusxasi: versiyani oshiradi va o'z yozuvini qo'shadi
      const { db } = await getDb();
      await db.execute(sql`WITH b AS (UPDATE meta SET version = version + 1 WHERE id = 1 RETURNING version)
        INSERT INTO records (kind, id, data, version, seq, created_version, created_seq) SELECT 'moderation', 'mod-other', ${JSON.stringify({ id: 'mod-other', orgId: KOSONSOY_ID, field: 'name', from: 'a', to: 'b', requestedBy: 'x', requestedAt: '2026-01-01T00:00:00+05:00', status: 'pending' })}::jsonb, b.version, 0, b.version, 0 FROM b`);
    });
    const before = await readMeta();
    const r = await command(kosonsoy, 'reportsApi.saveValues', [J1, { '1': { posts: 7 } }]);
    expect(r.status).toBe(200);
    expect(bumped).toBe(2);
    expect(r.body.version).toBe(before.version + 2);
    // boshqa nusxaning yozuvi ham dunyoga tushdi va javobda (baseVersion'dan keyingi) bor
    expect(dbStore.getState().moderation.some((m) => m.id === 'mod-other')).toBe(true);
    expect(r.body.changes.some((c) => c.id === 'mod-other')).toBe(true);
  });

  it("doimiy to'qnashuvda 409 va audit yozuvi", async () => {
    __setBeforeCommitHook(async () => {
      const { db } = await getDb();
      await db.execute(sql`UPDATE meta SET version = version + 1 WHERE id = 1`);
    });
    const r = await command(kosonsoy, 'reportsApi.saveValues', [J1, { '1': { posts: 8 } }]);
    expect(r.status).toBe(409);
    // xotiradagi holat orqaga qaytarilgan
    expect(dbStore.getState().submissions[J1].values['1']?.posts).toBe(7);
    __setBeforeCommitHook(null);
    const audit = await auditRows();
    expect(audit.at(-1)).toMatchObject({ command: 'reportsApi.saveValues', ok: false });
  });
});

describe('audit jurnali', () => {
  it('muvaffaqiyatli va rad etilgan amallar yoziladi', async () => {
    const audit = await auditRows();
    expect(audit.some((a) => a.command === 'reviewApi.accept' && a.ok === false && a.user_id === 'u-kosonsoy' && /ruxsat/.test(a.error ?? ''))).toBe(true);
    expect(audit.some((a) => a.command === 'reviewApi.accept' && a.ok === true && a.user_id === 'u-manager')).toBe(true);
    expect(audit.some((a) => a.command === 'auth.login' && a.ok)).toBe(true);
  });
});

describe('sessiya', () => {
  it("kirish → me → faoliyatsizlik muddati → 401", async () => {
    const c = await login('namangan');
    const me = await meGET(req('/api/auth/me', { cookie: c }));
    expect(me.status).toBe(200);
    expect(((await me.json()) as { role: string }).role).toBe('akm');
    expect(me.headers.get('cache-control')).toBe('no-store');
    // 31 daqiqa faoliyatsizlik
    const { db } = await getDb();
    await db.execute(sql`UPDATE sessions SET last_seen_at = now() - interval '31 minutes' WHERE user_id = 'u-nodirabegim'`);
    const after = await meGET(req('/api/auth/me', { cookie: c }));
    expect(after.status).toBe(401);
  });

  it('mutlaq muddat (8 soat)', async () => {
    const c = await login('namangan');
    const { db } = await getDb();
    await db.execute(sql`UPDATE sessions SET expires_at = now() - interval '1 minute' WHERE user_id = 'u-nodirabegim'`);
    expect((await meGET(req('/api/auth/me', { cookie: c }))).status).toBe(401);
  });

  it('cookie xususiyatlari va chiqish', async () => {
    const res = await loginPOST(req('/api/auth/login', { method: 'POST', body: { username: 'kosonsoy', password: 'demo1234', code: '123456' } }));
    const set = res.headers.get('set-cookie') ?? '';
    expect(set).toMatch(/akm_session=/);
    expect(set).toMatch(/HttpOnly/);
    expect(set).toMatch(/SameSite=Lax/);
    expect(set).toMatch(/Path=\//);
    const c = cookieFrom(res);
    const out = await logoutPOST(req('/api/auth/logout', { method: 'POST', cookie: c }));
    expect(out.headers.get('set-cookie')).toMatch(/Max-Age=0/);
    expect((await meGET(req('/api/auth/me', { cookie: c }))).status).toBe(401);
    expect((await command(c, 'notificationsApi.markRead', ['n1'])).status).toBe(401);
  });

  it("noto'g'ri kod, parol va foydalanuvchi rad etiladi; ko'p urinishda 429", async () => {
    __resetLoginLimitsForTests();
    const bad = (body: unknown) => loginPOST(req('/api/auth/login', { method: 'POST', body }));
    expect((await bad({ username: 'kosonsoy', password: 'demo1234', code: '000000' })).status).toBe(401);
    expect((await bad({ username: 'kosonsoy', password: '', code: '123456' })).status).toBe(401);
    expect((await bad({ username: 'nobody', password: 'demo1234', code: '123456' })).status).toBe(401);
    for (let i = 0; i < 8; i++) await bad({ username: 'kosonsoy', password: 'demo1234', code: '999999' });
    expect((await bad({ username: 'kosonsoy', password: 'demo1234', code: '123456' })).status).toBe(429);
    __resetLoginLimitsForTests();
  });

  it("ko'p rolli foydalanuvchi: rol tanlanmaguncha amal yo'q; faqat o'z rollari", async () => {
    const c = await login('admin');
    const me = (await (await meGET(req('/api/auth/me', { cookie: c }))).json()) as { role: string | null };
    expect(me.role).toBeNull();
    expect((await command(c, 'notificationsApi.markRead', ['m1'])).status).toBe(403);
    expect((await rolePOST(req('/api/auth/role', { method: 'POST', cookie: c, body: { role: 'akm' } }))).status).toBe(403);
    expect((await rolePOST(req('/api/auth/role', { method: 'POST', cookie: c, body: { role: 'manager' } }))).status).toBe(200);
    expect((await command(c, 'notificationsApi.markRead', ['m1'])).status).toBe(200);
  });

  it("demo kirish (provider) faqat mavjud foydalanuvchi va o'z roli bilan", async () => {
    const ok = await loginPOST(req('/api/auth/login', { method: 'POST', body: { provider: 'demo', userId: 'u-admin', role: 'leader' } }));
    expect(ok.status).toBe(200);
    expect(((await ok.json()) as { role: string }).role).toBe('leader');
    const bad = await loginPOST(req('/api/auth/login', { method: 'POST', body: { provider: 'demo', userId: 'u-kosonsoy', role: 'manager' } }));
    expect(bad.status).toBe(403);
  });

  it("boshqa saytdan kelgan POST rad etiladi", async () => {
    const r = await commandsPOST(req('/api/commands', { method: 'POST', cookie: manager, headers: { origin: 'https://evil.example' }, body: { name: 'reviewApi.accept', args: [J9], seed: newSeed() } }));
    expect(r.status).toBe(403);
  });
});

describe('sinxronlash', () => {
  it("since=0 — barcha o'zgarishlar; since=joriy — bo'sh", async () => {
    const meta = await readMeta();
    const all = (await (await syncGET(req('/api/sync?since=0', { cookie: leader }))).json()) as { version: number; changes: unknown[] };
    expect(all.version).toBe(meta.version);
    expect(all.changes.length).toBeGreaterThan(0);
    const none = (await (await syncGET(req(`/api/sync?since=${meta.version}`, { cookie: leader }))).json()) as { changes: unknown[] };
    expect(none.changes).toHaveLength(0);
    expect((await syncGET(req('/api/sync?since=0'))).status).toBe(401);
  });

  it('sovuq ishga tushish (keshsiz) bir xil holatni tiklaydi', async () => {
    const before = dbStore.getState();
    __resetWorldForTests();
    await syncFromDb();
    const after = dbStore.getState();
    expect(after.submissions[J1].values).toEqual(before.submissions[J1].values);
    expect(after.submissions[J9].status).toBe('accepted');
    expect(after.notifications.map((n) => n.id)).toEqual(before.notifications.map((n) => n.id));
    expect(after.moderation.map((n) => n.id)).toEqual(before.moderation.map((n) => n.id));
  });
});
