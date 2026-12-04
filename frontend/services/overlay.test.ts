// O'zgarishlar qatlami va amal urug'i (seed): mijozda optimistik bajarilgan amal serverda (boshqa do'kon nusxasida)
// qayta bajarilganda bir xil id'lar va bir xil holat; farq → qo'llash (inkremental va "sovuq" yuklash) bir xil natija.
import { beforeAll, describe, expect, it } from 'vitest';
import type { CampaignDraft } from './api';
import { campaignsApi, reportsApi, reviewApi, runCommand, setCommandSink, templatesApi, type CommandCall } from './api';
import { dbStore, disablePersistence, loadWorld } from './dbStore';
import { buildWorld, CURRENT_CAMPAIGN_ID, KOSONSOY_ID } from './mock/world';
import { applyChanges, dataOf, diffState, type Change, type DataState } from './overlay';
import { setActorProvider } from './commandContext';

const EPOCH = new Date('2026-10-08T10:00:00+05:00');
const J1 = `sub-${CURRENT_CAMPAIGN_ID}-${KOSONSOY_ID}-J1`;
const J9 = `sub-${CURRENT_CAMPAIGN_ID}-${KOSONSOY_ID}-J9`;

let actor: { userId: string | null; role: 'akm' | 'manager' | 'leader' | null } = { userId: null, role: null };

beforeAll(() => {
  disablePersistence();
  setActorProvider(() => actor);
});

function fresh(): DataState {
  loadWorld(buildWorld(EPOCH), { hydrated: true });
  return dataOf(dbStore.getState());
}

describe('amal urug\'i (seed) — mijoz va server bir xil id hosil qiladi', () => {
  it("qayta bajarish (boshqa do'konda) bir xil natija va holat beradi", async () => {
    const calls: CommandCall[] = [];
    fresh();
    setCommandSink((c) => calls.push(structuredClone(c)));
    try {
      actor = { userId: 'u-manager', role: 'manager' };
      const h1 = dbStore.getState().campaigns[CURRENT_CAMPAIGN_ID];
      const draft: CampaignDraft = {
        title: 'Seed testi',
        period: '2030-Q2',
        templateIds: h1.templateIds.slice(0, 2),
        audience: { levels: ['district'], regionIds: ['nm'] },
        opensAt: '2030-07-01T09:00:00+05:00',
        deadline: '2030-07-10T18:00:00+05:00',
        reminders: [3, 1],
        latePolicy: h1.latePolicy,
      };
      const cmpId = await campaignsApi.create(draft, true);
      const tplId = templatesApi.create({ code: 'ZZ1', title: 'Yangi shakl' });
      const comment = await reviewApi.commentCell(J9, '1/link', 'Tekshiring');
      actor = { userId: 'u-kosonsoy', role: 'akm' };
      await reportsApi.saveValues(J1, { '1': { posts: 3 } });
      const client = dataOf(dbStore.getState());

      expect(calls.map((c) => c.name)).toEqual(['campaignsApi.create', 'templatesApi.create', 'reviewApi.commentCell', 'reportsApi.saveValues']);

      // "server": toza dunyoda xuddi shu amallar shu seed va aktyor bilan
      fresh();
      const actors = [
        { userId: 'u-manager', role: 'manager' as const },
        { userId: 'u-manager', role: 'manager' as const },
        { userId: 'u-manager', role: 'manager' as const },
        { userId: 'u-kosonsoy', role: 'akm' as const },
      ];
      const results = calls.map((c, i) => runCommand(c.name, c.args, { seed: c.seed, actor: actors[i] }));
      expect(results[0]).toBe(cmpId);
      expect(results[1]).toBe(tplId);
      expect((results[2] as { id: string }).id).toBe(comment.id);
      const server = dataOf(dbStore.getState());

      // yozuvlar mazmuni bir xil (vaqt belgilari bundan mustasno — ular bir xil soniyada)
      const strip = (v: unknown) => JSON.parse(JSON.stringify(v).replace(/"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\+05:00"/g, '"T"'));
      expect(strip(server.campaigns[cmpId])).toEqual(strip(client.campaigns[cmpId]));
      expect(strip(server.templates[tplId])).toEqual(strip(client.templates[tplId]));
      expect(Object.keys(server.submissions).length).toBe(Object.keys(client.submissions).length);
      expect(server.notifications.map((n) => n.id)).toEqual(client.notifications.map((n) => n.id));
    } finally {
      setCommandSink(null);
      actor = { userId: null, role: null };
    }
  });
});

describe("farq va qo'llash", () => {
  it("inkremental qo'llash va sovuq yuklash bir xil holat (ro'yxat tartibi ham)", async () => {
    const base = fresh();
    const db: Change[] = []; // "records" jadvali: kind|id → oxirgi yozuv
    const upsert = (changes: Change[]) => {
      for (const c of changes) {
        const i = db.findIndex((x) => x.kind === c.kind && x.id === c.id);
        if (i >= 0) db[i] = { ...c, cv: db[i].cv, cs: db[i].cs };
        else db.push({ ...c, cv: c.version, cs: c.seq });
      }
    };
    let incremental: DataState = base;
    let v = 0;
    const step = async (fn: () => unknown) => {
      const before = dataOf(dbStore.getState());
      await fn();
      v++;
      const diff = diffState(before, dataOf(dbStore.getState())).map(({ isNew, ...c }) => ({ ...c, version: v, ...(isNew && { cv: v, cs: c.seq }) }));
      upsert(diff);
      incremental = applyChanges(incremental, diff);
    };
    actor = { userId: 'u-manager', role: 'manager' };
    await step(() => campaignsApi.remind(CURRENT_CAMPAIGN_ID, [KOSONSOY_ID, 'org-r-nm']));
    await step(() => reviewApi.accept(J9));
    const firstNote = dbStore.getState().notifications[0].id;
    await step(() => campaignsApi.remind(CURRENT_CAMPAIGN_ID, [KOSONSOY_ID]));
    // eski bildirishnoma yangilanadi (o'qildi) — tartibi o'zgarmasligi kerak
    actor = { userId: 'u-kosonsoy', role: 'akm' };
    const { notificationsApi } = await import('./api');
    await step(() => notificationsApi.markRead(firstNote));
    actor = { userId: null, role: null };

    const live = dataOf(dbStore.getState());
    const cold = applyChanges(base, [...db].sort((a, b) => (a.version ?? 0) - (b.version ?? 0) || (a.seq ?? 0) - (b.seq ?? 0)));
    for (const s of [incremental, cold]) {
      expect(s.notifications.map((n) => n.id)).toEqual(live.notifications.map((n) => n.id));
      expect(s.notifications.find((n) => n.id === firstNote)?.read).toBe(true);
      expect(s.submissions[J9].status).toBe('accepted');
      expect(s.submissions[J9].history.length).toBe(live.submissions[J9].history.length);
    }
  });

  it("o'chirilgan yozuv (data: null) qo'llanganda olib tashlanadi", () => {
    const base = fresh();
    const s = applyChanges(base, [{ kind: 'campaign', id: CURRENT_CAMPAIGN_ID, data: null, version: 1 }]);
    expect(s.campaigns[CURRENT_CAMPAIGN_ID]).toBeUndefined();
    expect(base.campaigns[CURRENT_CAMPAIGN_ID]).toBeDefined();
  });
});
