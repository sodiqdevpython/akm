import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';

// Node'ning o'rnatilgan localStorage'i ishlamaydi — xotiradagi nusxa (api.test.ts bilan bir xil). `failWith` —
// keyingi setItem'lar shu xatoni tashlaydi (kvota to'lishini taqlid qilish uchun).
const ls = vi.hoisted(() => {
  const mem = new Map<string, string>();
  const ctl = { failWith: null as Error | null, writes: 0, bytesWritten: 0 };
  Object.defineProperty(globalThis, 'localStorage', {
    configurable: true,
    value: {
      getItem: (k: string) => mem.get(k) ?? null,
      setItem: (k: string, v: string) => {
        if (ctl.failWith) throw ctl.failWith;
        ctl.writes++;
        ctl.bytesWritten += v.length;
        mem.set(k, v);
      },
      removeItem: (k: string) => void mem.delete(k),
      clear: () => mem.clear(),
      key: (i: number) => [...mem.keys()][i] ?? null,
      get length() {
        return mem.size;
      },
    },
  });
  return { mem, ctl };
});

const toastError = vi.hoisted(() => vi.fn());
vi.mock('sonner', () => ({ toast: { error: toastError, success: vi.fn() } }));

import type { AppNotification } from '@/types';
import { campaignsApi, reportsApi, type CampaignDraft } from './api';
import { buildWorld, CURRENT_CAMPAIGN_ID, SAMPLE_ORG_ID, type SubmissionRecord } from './mock/world';
import { FileStoreError, STORAGE_FULL_MESSAGE, getFile, isFileRef, listFiles, memoryFileBackend, putFile, setFileBackend, toFileStoreError } from './fileStore';
import {
  CORRUPT_MESSAGE,
  NOTIFICATIONS_PER_AUDIENCE,
  STORAGE_KEY,
  __resetPersistForTests,
  batch,
  capNotifications,
  collectGarbageFiles,
  compactSubmission,
  expandSubmission,
  flushPersist,
  loadWorld,
  markDirty,
  migrateInlineFiles,
  useDb,
  validatePersisted,
} from './store';

const quotaError = () => Object.assign(new Error('The quota has been exceeded.'), { name: 'QuotaExceededError', code: 22 });
const stored = () => ls.mem.get(STORAGE_KEY) ?? '';

function seed() {
  const w = buildWorld(new Date('2026-10-08T10:00:00+05:00'));
  useDb.setState({
    now: w.now,
    regions: w.regions,
    users: w.users,
    notifications: w.notifications,
    moderation: w.moderation,
    templates: Object.fromEntries(w.templates.map((t) => [t.id, t])),
    campaigns: Object.fromEntries(w.campaigns.map((c) => [c.id, c])),
    submissions: Object.fromEntries(w.submissions.map((s) => [s.id, s])),
    orgs: Object.fromEntries(w.orgs.map((o) => [o.id, o])),
    genOrgs: w.genOrgs,
    settings: w.settings,
    dirty: { submissions: {}, templates: {}, campaigns: {}, orgs: {}, settings: false },
    hydrated: true,
  });
  flushPersist();
  ls.mem.clear();
}

beforeAll(seed);
beforeEach(() => {
  __resetPersistForTests();
  ls.ctl.failWith = null;
  toastError.mockClear();
  setFileBackend(memoryFileBackend());
});
afterEach(() => {
  vi.useRealTimers();
});

describe('Y22 — e\'lon qilish: bitta paket, ixcham saqlash', () => {
  it("2000 ga yaqin hisobotli e'lon: bitta dirty commit, baza ixcham, tez", async () => {
    const h1 = useDb.getState().campaigns[CURRENT_CAMPAIGN_ID];
    const draft: CampaignDraft = {
      title: 'Yuklama testi',
      period: '2027-H1',
      templateIds: h1.templateIds,
      audience: { levels: ['region', 'district'] },
      opensAt: '2027-07-01T09:00:00+05:00',
      deadline: '2027-07-10T18:00:00+05:00',
      reminders: [3, 1],
      latePolicy: h1.latePolicy,
    };
    let dirtyCommits = 0;
    const unsub = useDb.subscribe((s, p) => {
      if (s.dirty !== p.dirty) dirtyCommits++;
    });
    const before = stored().length;
    const id = await campaignsApi.create(draft, false);
    dirtyCommits = 0;
    const writesBefore = ls.ctl.writes;
    const t0 = performance.now();
    await campaignsApi.publish(id);
    const publishMs = performance.now() - t0;
    unsub();
    const subs = Object.values(useDb.getState().submissions).filter((s) => s.campaignId === id);
    expect(subs.length).toBeGreaterThan(1500);
    // har hisobot uchun alohida setState emas — bitta paket
    expect(dirtyCommits).toBe(1);
    // yozish kechiktirilgan: e'lon qilish davomida localStorage'ga hali yozilmagan
    expect(ls.ctl.writes).toBe(writesBefore);
    const t1 = performance.now();
    expect(flushPersist()).toBe(true);
    const flushMs = performance.now() - t1;
    const size = stored().length;
    console.log(`[Y22] publish: ${subs.length} hisobot, ${publishMs.toFixed(0)} ms (+ flush ${flushMs.toFixed(0)} ms); baza ${(before / 1024).toFixed(1)} KB → ${(size / 1024).toFixed(1)} KB`);
    expect(publishMs).toBeLessThan(1000);
    // ixcham format (bo'sh maydonlar, id va dirty xaritasisiz): ~225 bayt/hisobot bildirishnomalar bilan (avval ~365)
    expect(size / subs.length).toBeLessThan(250);
  });

  it("v2 aylanma: saqlangan → tiklangan hisobotlar va dirty belgilari bir xil", async () => {
    flushPersist();
    const st = useDb.getState();
    const someDirty = Object.keys(st.dirty.submissions).slice(0, 5);
    expect(someDirty.length).toBeGreaterThan(0);
    const stored0 = JSON.parse(stored());
    expect(stored0.state.dirty.submissions).toBeUndefined();
    await useDb.persist.rehydrate();
    const after = useDb.getState();
    for (const id of someDirty) {
      expect(after.dirty.submissions[id]).toBe(true);
      expect(JSON.parse(JSON.stringify(after.submissions[id]))).toEqual(JSON.parse(JSON.stringify(st.submissions[id])));
    }
  });

  it("sahifa yangilanishi (loadWorld → rehydrate): saqlangan o'zgarishlar asos dunyo bilan ustidan yozilmaydi", async () => {
    flushPersist();
    const st = useDb.getState();
    const id = Object.keys(st.dirty.submissions)[0];
    expect(id).toBeDefined();
    const before = JSON.stringify(st.submissions[id]);
    // boot(): toza asos dunyo yuklanadi (persist middleware yozuvni navbatga qo'yadi), keyin localStorage'dan tiklanadi
    loadWorld(buildWorld(new Date('2026-10-08T10:00:00+05:00')), { hydrated: false });
    expect(Object.keys(useDb.getState().dirty.submissions)).toHaveLength(0);
    await useDb.persist.rehydrate();
    const after = useDb.getState();
    expect(after.dirty.submissions[id]).toBe(true);
    expect(JSON.stringify(after.submissions[id])).toEqual(before);
  });

  it('ixcham yozuv tiklanganda asl yozuvga teng', () => {
    const s = Object.values(useDb.getState().submissions).find((x) => x.status === 'not_started' && !x.gen)!;
    const c = compactSubmission(s);
    expect(Object.keys(c)).not.toContain('comments');
    expect(Object.keys(c)).not.toContain('score');
    expect(Object.keys(c)).not.toContain('id');
    expect(expandSubmission(JSON.parse(JSON.stringify(c)), s.id)).toEqual(JSON.parse(JSON.stringify(s)));
    const busy = Object.values(useDb.getState().submissions).find((x) => x.history.length > 0 && x.returnCount > 0)!;
    expect(expandSubmission(JSON.parse(JSON.stringify(compactSubmission(busy))), busy.id)).toEqual(JSON.parse(JSON.stringify(busy)));
  });

  it('batch(): bir nechta markDirty — bitta setState', () => {
    let n = 0;
    const unsub = useDb.subscribe(() => n++);
    const ids = Object.keys(useDb.getState().submissions).slice(0, 50);
    batch(() => {
      for (const id of ids) markDirty('submissions', id);
    });
    unsub();
    expect(n).toBe(1);
    for (const id of ids) expect(useDb.getState().dirty.submissions[id]).toBe(true);
  });
});

describe('Y22 — kechiktirilgan yozish va kvota', () => {
  it('avtosaqlash har tugmada butun bazani yozmaydi: 300 ms ichidagi o\'zgarishlar bitta yozuv', async () => {
    vi.useFakeTimers();
    const id = Object.values(useDb.getState().submissions).find((s) => s.orgId === SAMPLE_ORG_ID && ['draft', 'returned', 'not_started'].includes(s.status))!.id;
    flushPersist();
    const w0 = ls.ctl.writes;
    for (let i = 0; i < 20; i++) {
      useDb.setState((s) => ({ submissions: { ...s.submissions, [id]: { ...s.submissions[id], values: { '1': { x: i } } } } }));
      markDirty('submissions', id);
    }
    expect(ls.ctl.writes).toBe(w0);
    vi.advanceTimersByTime(350);
    expect(ls.ctl.writes).toBe(w0 + 1);
    expect(JSON.parse(stored()).state.submissions[id].values['1'].x).toBe(19);
  });

  it("kvota to'lsa — o'zbekcha xabar, ma'lumot xotirada qoladi va keyin qayta yoziladi", () => {
    vi.useFakeTimers();
    const id = Object.keys(useDb.getState().submissions)[3];
    ls.ctl.failWith = quotaError();
    useDb.setState((s) => ({ submissions: { ...s.submissions, [id]: { ...s.submissions[id], updatedAt: '2030-01-01T00:00:00+05:00' } } }));
    markDirty('submissions', id);
    expect(flushPersist()).toBe(false);
    vi.runAllTimers();
    expect(toastError).toHaveBeenCalledWith(STORAGE_FULL_MESSAGE, expect.anything());
    // xotirada o'zgarish bor (jim yo'qolmaydi)
    expect(useDb.getState().submissions[id].updatedAt).toBe('2030-01-01T00:00:00+05:00');
    // joy bo'shagach — kutilayotgan yozuv qayta yoziladi
    ls.ctl.failWith = null;
    expect(flushPersist()).toBe(true);
    expect(JSON.parse(stored()).state.submissions[id].updatedAt).toBe('2030-01-01T00:00:00+05:00');
  });
});

describe('Y22 — bildirishnomalar chegarasi', () => {
  it('har auditoriya uchun eng yangi 300 tasi qoladi', () => {
    const mk = (i: number, orgId?: string): AppNotification => ({ id: `n${orgId ?? 'm'}${i}`, userRole: orgId ? 'akm' : 'manager', orgId, kind: 'reminder', title: 't', body: 'b', at: '2026-01-01', read: false });
    const list = [...Array.from({ length: 450 }, (_, i) => mk(i)), ...Array.from({ length: 20 }, (_, i) => mk(i, 'org-x'))];
    const capped = capNotifications(list);
    expect(capped.filter((n) => n.userRole === 'manager')).toHaveLength(NOTIFICATIONS_PER_AUDIENCE);
    expect(capped.filter((n) => n.orgId === 'org-x')).toHaveLength(20);
    // eng yangilari (ro'yxat boshi) saqlanadi
    expect(capped[0].id).toBe('nm0');
    expect(capped.some((n) => n.id === 'nm449')).toBe(false);
  });

  it('saqlangan bildirishnomalar ham cheklanadi', () => {
    const many = Array.from({ length: 700 }, (_, i): AppNotification => ({ id: `x${i}`, userRole: 'manager', kind: 'reminder', title: 't', body: 'b', at: '2026-01-01', read: false }));
    const prev = useDb.getState().notifications;
    useDb.setState({ notifications: many });
    flushPersist();
    expect(JSON.parse(stored()).state.notifications.length).toBe(NOTIFICATIONS_PER_AUDIENCE);
    useDb.setState({ notifications: prev });
  });
});

describe('Y22 — tiklashda tekshiruv va migratsiya', () => {
  it('buzilgan JSON — toza dunyo, kalit o\'chiriladi, foydalanuvchi ogohlantiriladi', async () => {
    vi.useFakeTimers();
    const before = useDb.getState().submissions;
    flushPersist();
    ls.mem.set(STORAGE_KEY, '{"state": {"submissions": ');
    await useDb.persist.rehydrate();
    // buzilgan yozuv darhol o'chiriladi…
    expect(ls.mem.has(STORAGE_KEY)).toBe(false);
    vi.runAllTimers();
    expect(useDb.getState().submissions).toBe(before);
    expect(useDb.getState().hydrated).toBe(true);
    expect(toastError).toHaveBeenCalledWith(CORRUPT_MESSAGE, expect.anything());
    // …keyingi yozuv — yaroqli holat
    if (ls.mem.has(STORAGE_KEY)) expect(() => JSON.parse(stored())).not.toThrow();
  });

  it("sxemaga mos kelmaydigan ma'lumot (masalan, hisobot holati noto'g'ri) — rad etiladi", async () => {
    vi.useFakeTimers();
    const before = useDb.getState().submissions;
    const bad = { state: { submissions: { s1: { id: 's1', campaignId: 'c', orgId: 'o', templateId: 't', status: 'nonsense', updatedAt: 'x' } }, templates: {}, campaigns: {}, orgs: {}, notifications: [], moderation: [], dirty: {} }, version: 2 };
    flushPersist();
    ls.mem.set(STORAGE_KEY, JSON.stringify(bad));
    await useDb.persist.rehydrate();
    expect(ls.mem.has(STORAGE_KEY)).toBe(false);
    vi.runAllTimers();
    expect(useDb.getState().submissions).toBe(before);
    expect(useDb.getState().submissions.s1).toBeUndefined();
    expect(stored()).not.toContain('nonsense');
    expect(toastError).toHaveBeenCalledWith(CORRUPT_MESSAGE, expect.anything());
    expect(validatePersisted(bad.state).ok).toBe(false);
    expect(validatePersisted({ ...bad.state, submissions: {} }).ok).toBe(true);
  });

  it("v1 → v2: to'liq yozuvlar o'qiladi, data URL fayllar IndexedDB'ga ko'chiriladi", async () => {
    const st = useDb.getState();
    const org = Object.values(st.orgs).find((o) => o.id === SAMPLE_ORG_ID)!;
    const photo = 'data:image/png;base64,iVBORw0KGgo=';
    const att = 'data:text/plain;base64,SGVsbG8=';
    const sub = Object.values(st.submissions).find((s) => s.orgId === SAMPLE_ORG_ID && s.campaignId === CURRENT_CAMPAIGN_ID)!;
    const v1Sub: SubmissionRecord = { ...sub, attachments: [{ id: 'a1', name: 'akt.txt', size: 5, mime: 'text/plain', uploadedAt: '2026-01-01', uploadedBy: 'x', dataUrl: att }] };
    const v1 = {
      version: 1,
      state: {
        submissions: { [sub.id]: v1Sub },
        templates: {},
        campaigns: {},
        orgs: { [org.id]: { ...org, profile: { ...org.profile, director: { ...org.profile.director, photoUrl: photo }, photos: [{ id: 'p1', url: photo, caption: 'Bino', kind: 'exterior' }] } } },
        genOrgs: {},
        notifications: Array.from({ length: 400 }, (_, i) => ({ id: `v1-${i}`, userRole: 'manager', kind: 'reminder', title: 't', body: 'b', at: '2026-01-01', read: false })),
        moderation: [],
        dirty: { submissions: { [sub.id]: true }, templates: {}, campaigns: {}, orgs: { [org.id]: true }, settings: false },
      },
    };
    flushPersist();
    ls.mem.set(STORAGE_KEY, JSON.stringify(v1));
    await useDb.persist.rehydrate();
    expect(useDb.getState().notifications.length).toBe(NOTIFICATIONS_PER_AUDIENCE);
    expect(useDb.getState().orgs[org.id].profile.photos[0].url).toBe(photo);
    // ikki marta parallel chaqirilsa ham (StrictMode) fayllar bir nusxada
    const [a1, a2] = await Promise.all([migrateInlineFiles(), migrateInlineFiles()]);
    expect([a1, a2]).toEqual([2, 2]);
    expect(await listFiles()).toHaveLength(2);
    const o = useDb.getState().orgs[org.id];
    expect(isFileRef(o.profile.photos[0].url)).toBe(true);
    // bir xil data URL — bitta fayl
    expect(o.profile.director.photoUrl).toBe(o.profile.photos[0].url);
    const a = useDb.getState().submissions[sub.id].attachments[0];
    expect(isFileRef(a.dataUrl)).toBe(true);
    const f = await getFile(a.dataUrl!);
    expect(f?.blob.type).toBe('text/plain');
    expect(await f!.blob.text()).toBe('Hello');
    flushPersist();
    expect(stored()).not.toContain('data:');
    expect(JSON.parse(stored()).version).toBe(2);
  });

  it("yetim fayllar yig'ishtiriladi, havola qilinganlari va yangilari qoladi", async () => {
    vi.useFakeTimers({ now: new Date('2026-10-08T10:00:00Z') });
    const used = await putFile(new Blob(['a']));
    const orphan = await putFile(new Blob(['b']));
    vi.setSystemTime(new Date('2026-10-08T12:00:00Z'));
    const fresh = await putFile(new Blob(['c']));
    const org = useDb.getState().orgs[SAMPLE_ORG_ID];
    useDb.setState((s) => ({ orgs: { ...s.orgs, [org.id]: { ...org, profile: { ...org.profile, photos: [{ id: 'p', url: used, caption: '', kind: 'hall' }] } } } }));
    markDirty('orgs', org.id);
    expect(await collectGarbageFiles()).toBeGreaterThanOrEqual(1);
    expect(await getFile(used)).toBeDefined();
    expect(await getFile(orphan)).toBeUndefined();
    expect(await getFile(fresh)).toBeDefined();
  });
});

describe('Y22 — fayl ombori xatolari', () => {
  it("kvota xatosi o'zbekcha FileStoreError ga aylanadi", async () => {
    setFileBackend({ ...memoryFileBackend(), put: async () => Promise.reject(quotaError()) });
    await expect(putFile(new Blob(['x']))).rejects.toThrow(STORAGE_FULL_MESSAGE);
    const e = toFileStoreError(Object.assign(new Error('x'), { name: 'NS_ERROR_DOM_QUOTA_REACHED' }));
    expect(e).toBeInstanceOf(FileStoreError);
    expect(e.quota).toBe(true);
    expect(toFileStoreError(new Error('disk')).quota).toBe(false);
  });

  it('biriktirma havola bilan saqlanadi (data URL emas)', async () => {
    const sub = Object.values(useDb.getState().submissions).find((s) => s.orgId === SAMPLE_ORG_ID && ['draft', 'returned', 'not_started'].includes(s.status))!;
    const ref = await putFile(new Blob(['pdf']), 'a.pdf');
    const att = await reportsApi.addAttachment(sub.id, { name: 'a.pdf', size: 3, mime: 'application/pdf', dataUrl: ref });
    flushPersist();
    const saved = JSON.parse(stored()).state.submissions[sub.id].attachments.find((a: { id: string }) => a.id === att.id);
    expect(saved.dataUrl).toBe(ref);
  });
});
