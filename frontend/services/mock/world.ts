// Mock "dunyo": tashkilotlar, foydalanuvchilar, e'lonlar tarixi va hisobotlar holati.
// Deterministik: har yuklanishda bir xil. Hisobot qiymatlari dangasa (lazy) yaratiladi — values.ts.

import { addDays, setHours, setMinutes, startOfDay, subDays } from 'date-fns';
import type {
  AppNotification,
  Campaign,
  ModerationRequest,
  Organization,
  PeriodKey,
  Region,
  ReportTemplate,
  ScoringSettings,
  StatusEvent,
  Submission,
  SubmissionStatus,
  User,
} from '@/types';
import { SAMPLE_ORG_KEY, seedScoringSettings, seedTemplates } from '@/lib/seed';
import { suggestCampaignTitle } from '@/lib/periods';
import { REGIONS } from './geo';
import { PHONE_CODES, personName, phone, slugify, streetAddress } from './people';
import { between, intBetween, pick, rngFor, shuffle } from './rng';
import { ERROR_KINDS_BY_TEMPLATE, registerTemplates, type ErrorKind, type GenOrg } from './values';

export interface SubmissionRecord extends Submission {
  /** qiymatlar hali yaratilmagan — generator parametrlari */
  gen?: { errors: ErrorKind[]; fill?: number };
}

export interface World {
  now: string;
  regions: Region[];
  orgs: Organization[];
  genOrgs: Record<string, GenOrg>;
  users: User[];
  templates: ReportTemplate[];
  campaigns: Campaign[];
  submissions: SubmissionRecord[];
  settings: ScoringSettings;
  notifications: AppNotification[];
  moderation: ModerationRequest[];
}

export const NATIONAL_ID = 'org-nl';
export const SAMPLE_ORG_ID = 'org-r-nm';
export const KOSONSOY_ID = 'org-d-nm-01';
export const CURRENT_CAMPAIGN_ID = 'cmp-2026-h1';

const TZ = '+05:00';
export function isoTz(d: Date): string {
  // Asia/Tashkent (UTC+5, yozgi vaqt yo'q)
  const t = new Date(d.getTime() + 5 * 3600_000);
  return t.toISOString().slice(0, 19) + TZ;
}

function at(d: Date, h: number, m = 0) {
  return setMinutes(setHours(d, h), m);
}

const QUARTERLY = ['J1', 'J2', 'J3', 'J4', 'J5', 'J9'];
const HALF_YEAR = ['J1', 'J2', 'J3', 'J4', 'J5', 'J6', 'J9', 'J10', 'IR'];

function historyCampaigns(): { id: string; period: PeriodKey; opens: string; deadline: string; codes: string[] }[] {
  return [
    { id: 'cmp-2025-q1', period: '2025-Q1', opens: '2025-04-01T09:00:00+05:00', deadline: '2025-04-10T18:00:00+05:00', codes: QUARTERLY },
    { id: 'cmp-2025-q2', period: '2025-Q2', opens: '2025-07-01T09:00:00+05:00', deadline: '2025-07-10T18:00:00+05:00', codes: QUARTERLY },
    { id: 'cmp-2025-q3', period: '2025-Q3', opens: '2025-10-01T09:00:00+05:00', deadline: '2025-10-10T18:00:00+05:00', codes: QUARTERLY },
    { id: 'cmp-2025-q4', period: '2025-Q4', opens: '2026-01-05T09:00:00+05:00', deadline: '2026-01-15T18:00:00+05:00', codes: QUARTERLY },
    { id: 'cmp-2026-q1', period: '2026-Q1', opens: '2026-04-01T09:00:00+05:00', deadline: '2026-04-10T18:00:00+05:00', codes: QUARTERLY },
    { id: 'cmp-2026-q2', period: '2026-Q2', opens: '2026-07-01T09:00:00+05:00', deadline: '2026-07-10T18:00:00+05:00', codes: QUARTERLY },
  ];
}

/* ───────────────────────── tashkilotlar ───────────────────────── */

function buildOrgs(): { regions: Region[]; orgs: Organization[]; genOrgs: Record<string, GenOrg> } {
  const regions: Region[] = REGIONS.map((r) => ({ id: r.id, name: r.name, shortName: r.shortName, population: r.population, tile: r.tile }));
  const orgs: Organization[] = [];
  const genOrgs: Record<string, GenOrg> = {};

  orgs.push({
    id: NATIONAL_ID,
    level: 'national',
    parentId: null,
    name: "O'zbekiston Milliy kutubxonasi",
    shortName: 'Milliy kutubxona',
    type: 'Milliy kutubxona',
    regionId: 'ts',
    status: 'active',
    history: [],
    profile: {
      fullName: "Alisher Navoiy nomidagi O'zbekiston Milliy kutubxonasi",
      stir: '200833221',
      foundedYear: 1870,
      director: { fullName: 'Direktor', position: 'Direktor' },
      directorHistory: [],
      address: { region: 'Toshkent shahri', district: 'Yunusobod', street: 'Navoiy ko\'chasi, 1-uy' },
      location: { lat: 41.3159, lng: 69.2785 },
      contacts: { phones: ['+998 (71) 232-83-94'], website: 'https://natlib.uz' },
      workingHours: [],
      photos: [],
      building: {},
      social: { website: 'https://natlib.uz' },
      mobilePoints: [],
    },
  });

  for (const r of REGIONS) {
    const rid = `org-r-${r.id}`;
    const rng = rngFor(rid, 'profile');
    const isSample = r.id === 'nm';
    const factor = isSample ? 1 : Math.round(between(rngFor(rid, 'factor'), 0.6, 1.4) * 100) / 100;
    const slug = isSample ? 'namangan' : slugify(r.shortName);
    const social = isSample
      ? {
          website: 'https://namangan.natlib.uz',
          facebook: 'https://facebook.com/namangan.vakm',
          instagram: 'https://instagram.com/nodirabegim_akm',
          telegramChannel: 'https://t.me/namanganakm',
          youtube: 'https://www.youtube.com/@Nod1rabegimAKM',
        }
      : {
          website: `https://${slug}.natlib.uz`,
          facebook: rng() < 0.8 ? `https://facebook.com/${slug}.akm` : undefined,
          instagram: `https://instagram.com/${slug}_akm`,
          telegramChannel: `https://t.me/${slug}akm`,
          telegramGroup: rng() < 0.3 ? `https://t.me/${slug}akm_chat` : undefined,
          youtube: rng() < 0.6 ? `https://www.youtube.com/@${slug}akm` : undefined,
          x: rng() < 0.15 ? `https://x.com/${slug}akm` : undefined,
        };
    orgs.push(makeOrg({
      id: rid,
      level: 'region',
      parentId: NATIONAL_ID,
      name: r.akmName,
      shortName: isSample ? 'Nodirabegim AKM' : `${r.shortName} AKM`,
      type: 'Viloyat AKM',
      region: r,
      district: r.districts.find((d) => d.endsWith('shahri')) ?? r.shortName,
      social,
      rng,
      complete: isSample ? 0.12 : rng(),
      population: r.population,
      big: true,
    }));
    genOrgs[rid] = { id: rid, key: isSample ? SAMPLE_ORG_KEY : rid, level: 'region', factor, social };

    r.districts.forEach((d, i) => {
      const did = `org-d-${r.id}-${String(i + 1).padStart(2, '0')}`;
      const drng = rngFor(did, 'profile');
      const isCity = d.endsWith('shahri');
      const dslug = slugify(d.replace(/ (tumani|shahri)$/, ''));
      const dsocial = {
        website: drng() < 0.3 ? `https://${dslug}.akm.uz` : undefined,
        facebook: drng() < 0.35 ? `https://facebook.com/${dslug}.takm` : undefined,
        instagram: drng() < 0.55 ? `https://instagram.com/${dslug}_takm` : undefined,
        telegramChannel: `https://t.me/${dslug}_takm`,
        youtube: drng() < 0.12 ? `https://www.youtube.com/@${dslug}takm` : undefined,
      };
      const name = isCity ? `${d.replace(' shahri', '')} shahar axborot-kutubxona markazi` : `${d.replace(' tumani', '')} tuman axborot-kutubxona markazi`;
      orgs.push(makeOrg({
        id: did,
        level: 'district',
        parentId: rid,
        name,
        shortName: `${d.replace(/ (tumani|shahri)$/, '')} ${isCity ? 'SHAKM' : 'TAKM'}`,
        type: isCity ? 'Shahar AKM' : 'Tuman AKM',
        region: r,
        district: d,
        social: dsocial,
        rng: drng,
        complete: drng(),
        population: Math.round((r.population / r.districts.length) * between(drng, 0.6, 1.4)),
        big: false,
      }));
      genOrgs[did] = {
        id: did,
        key: did,
        level: 'district',
        factor: Math.round(between(rngFor(did, 'factor'), 0.05, 0.25) * 1000) / 1000,
        social: dsocial,
      };
    });
  }
  return { regions, orgs, genOrgs };
}

function makeOrg(a: {
  id: string;
  level: 'region' | 'district';
  parentId: string;
  name: string;
  shortName: string;
  type: Organization['type'];
  region: (typeof REGIONS)[number];
  district: string;
  social: Organization['profile']['social'];
  rng: () => number;
  complete: number;
  population: number;
  big: boolean;
}): Organization {
  const { rng } = a;
  const dir = personName(rng);
  const code = PHONE_CODES[a.region.id];
  const hasPhotos = a.complete > 0.25;
  const hasLocation = a.complete > 0.15;
  const photoCount = hasPhotos ? intBetween(rng, 1, 3) : 0;
  const appointed = isoTz(subDays(new Date('2026-06-01T00:00:00Z'), intBetween(rng, 30, 2400))).slice(0, 10);
  return {
    id: a.id,
    level: a.level,
    parentId: a.parentId,
    name: a.name,
    shortName: a.shortName,
    type: a.type,
    regionId: a.region.id,
    status: 'active',
    history: [],
    profile: {
      fullName: a.name,
      stir: a.complete > 0.1 ? String(200000000 + Math.floor(rng() * 99999999)) : undefined,
      foundedYear: a.big ? intBetween(rng, 1920, 1975) : intBetween(rng, 1950, 2012),
      director: {
        fullName: dir.fullName,
        position: 'Direktor',
        phone: phone(rng, code),
        email: `${slugify(a.shortName)}@akm.uz`,
        appointedAt: appointed,
        photoUrl: a.complete > 0.4 ? `/placeholders/person-${dir.female ? 'f' : 'm'}.svg` : undefined,
      },
      directorHistory: [{ fullName: dir.fullName, from: appointed, to: null }],
      address: { region: a.region.name, district: a.district, street: streetAddress(rng), landmark: a.complete > 0.5 ? 'Hokimiyat binosi yonida' : undefined },
      location: hasLocation
        ? { lat: a.region.center.lat + between(rng, -0.35, 0.35), lng: a.region.center.lng + between(rng, -0.5, 0.5) }
        : undefined,
      contacts: { phones: [phone(rng, code)], email: `${slugify(a.shortName)}@akm.uz`, website: a.social.website },
      workingHours: (['Du', 'Se', 'Ch', 'Pa', 'Ju', 'Sh', 'Ya'] as const).map((day) => ({
        day,
        open: day === 'Ya' ? null : '09:00',
        close: day === 'Ya' ? null : day === 'Sh' ? '15:00' : '18:00',
      })),
      photos: Array.from({ length: photoCount }, (_, i) => ({
        id: `${a.id}-ph${i}`,
        url: `/placeholders/library-${(i % 3) + 1}.svg`,
        caption: ['Bino tashqi ko\'rinishi', "O'quv zali", 'Abonement'][i % 3],
        kind: (['exterior', 'hall', 'interior'] as const)[i % 3],
        isMain: i === 0,
      })),
      building: {
        areaM2: a.big ? intBetween(rng, 1800, 6000) : intBetween(rng, 150, 900),
        readingRooms: a.big ? intBetween(rng, 4, 12) : intBetween(rng, 1, 3),
        seats: a.big ? intBetween(rng, 150, 600) : intBetween(rng, 20, 80),
        computers: a.big ? intBetween(rng, 25, 120) : intBetween(rng, 2, 15),
        wifi: a.big || rng() < 0.7,
      },
      social: a.social,
      mobilePoints: a.big
        ? [
            { id: `${a.id}-mp1`, name: "Ko'chma kutubxona — mahalla punkti", address: streetAddress(rng), kind: "ko'chma punkt" },
            { id: `${a.id}-mp2`, name: 'Maktab qoshidagi filial', address: streetAddress(rng), kind: 'filial' },
          ]
        : rng() < 0.4
          ? [{ id: `${a.id}-mp1`, name: "Ko'chma kutubxona punkti", address: streetAddress(rng), kind: "ko'chma punkt" }]
          : [],
      population: a.population,
    },
  };
}

/* ───────────────────────── foydalanuvchilar ───────────────────────── */

export const DEMO_USERS: User[] = [
  { id: 'u-leader', fullName: 'Saidov Anvar Rustamovich', login: 'rahbar', roles: ['leader'], orgId: NATIONAL_ID, position: 'Direktor o\'rinbosari', phone: '+998 (71) 232-83-10' },
  { id: 'u-manager', fullName: 'Karimova Nilufar Olimovna', login: 'boshqaruvchi', roles: ['manager'], orgId: NATIONAL_ID, position: "Hududiy AKMlar bilan ishlash bo'limi bosh mutaxassisi", phone: '+998 (71) 232-83-45' },
  { id: 'u-nodirabegim', fullName: 'Tursunova Madina Akmalovna', login: 'namangan', roles: ['akm'], orgId: SAMPLE_ORG_ID, position: 'Metodik bo\'lim mudiri', phone: '+998 (69) 227-14-02' },
  { id: 'u-kosonsoy', fullName: 'Ergashev Sherzod Baxtiyorovich', login: 'kosonsoy', roles: ['akm'], orgId: KOSONSOY_ID, position: 'Direktor', phone: '+998 (69) 412-33-18' },
  { id: 'u-admin', fullName: 'Nazarova Feruza Tohirovna', login: 'admin', roles: ['manager', 'leader'], orgId: NATIONAL_ID, position: 'Axborot tizimlari bo\'limi boshlig\'i' },
];

/* ───────────────────────── hisobotlar ───────────────────────── */

type OrgGroup = 'accepted' | 'in_review' | 'returned' | 'draft' | 'not_started';

function orgGroup(orgId: string): OrgGroup {
  const r = rngFor(orgId, 'group-2026h1')();
  if (r < 0.6) return 'accepted';
  if (r < 0.75) return 'in_review';
  if (r < 0.85) return 'returned';
  if (r < 0.95) return 'draft';
  return 'not_started';
}

const SAMPLE_PLAN: Record<string, SubmissionStatus> = {
  J1: 'accepted',
  J2: 'draft',
  J3: 'returned',
  J4: 'accepted',
  J5: 'draft',
  J6: 'draft',
  J9: 'accepted',
  J10: 'in_review',
  IR: 'draft',
};

const KOSONSOY_PLAN: Record<string, { status: SubmissionStatus; fill?: number; errors?: ErrorKind[] }> = {
  J1: { status: 'draft', fill: 0.6 },
  J2: { status: 'not_started', fill: 0 },
  J3: { status: 'draft', fill: 0.5 },
  J4: { status: 'accepted' },
  J5: { status: 'returned', errors: ['url'] },
  J6: { status: 'draft', fill: 0.7, errors: ['rate_as_people'] },
  J9: { status: 'submitted' },
  J10: { status: 'not_started', fill: 0 },
  IR: { status: 'draft', fill: 0.4 },
};

function pickErrors(rng: () => number, code: string, prob: number, allowBlock: boolean): ErrorKind[] {
  if (rng() >= prob) return [];
  const kinds = ERROR_KINDS_BY_TEMPLATE[code]?.filter((k) => allowBlock || k !== 'composite') ?? [];
  if (!kinds.length) return [];
  return shuffle(rng, kinds).slice(0, Math.min(kinds.length, intBetween(rng, 1, 3)));
}

function emptyScore() {
  return { base: 100, deductions: [], emptyRequired: { count: 0, penalty: 0 }, blockers: 0, total: 100 };
}

function ev(from: SubmissionStatus | null, to: SubmissionStatus, when: Date, by: string, byRole: StatusEvent['byRole'], note?: string, cells?: string[]): StatusEvent {
  return { id: `ev-${to}-${when.getTime()}`, from, to, at: isoTz(when), by, byRole, note, cells };
}

function buildSubmission(a: {
  campaign: Campaign;
  org: Organization;
  template: ReportTemplate;
  status: SubmissionStatus;
  errors: ErrorKind[];
  fill?: number;
  now: Date;
  rng: () => number;
  late?: number;
  returnedBefore?: boolean;
  returnNote?: string;
  returnCells?: string[];
}): SubmissionRecord {
  const { campaign, org, template, status, rng } = a;
  const opens = new Date(campaign.opensAt);
  const deadline = new Date(campaign.deadline);
  const horizon = Math.min(a.now.getTime(), deadline.getTime());
  const span = Math.max(3600_000, horizon - opens.getTime());
  // barcha voqealar "hozir" (yoki muddat)dan oldin bo'lishi kerak
  const cap = (d: Date, slackMin = 5) => new Date(Math.min(d.getTime(), horizon - slackMin * 60_000));
  const created = new Date(opens.getTime() + span * between(rng, 0.02, 0.25));
  let submitted = new Date(opens.getTime() + span * between(rng, 0.3, 0.7));
  if (a.late) submitted = addDays(deadline, a.late);
  const history: StatusEvent[] = [];
  const akm = `AKM xodimi (${org.shortName})`;
  const manager = 'Karimova N.O.';
  if (status !== 'not_started' && status !== 'missed') history.push(ev('not_started', 'draft', created, akm, 'akm'));
  let returnCount = 0;
  let acceptedAt: string | undefined;
  let submittedAt: string | undefined;
  if (['submitted', 'in_review', 'returned', 'accepted'].includes(status)) {
    history.push(ev('draft', 'submitted', submitted, akm, 'akm'));
    submittedAt = isoTz(submitted);
    const step = (from: Date, h1: number, h2: number, slack: number) => (a.late ? new Date(from.getTime() + 3600_000 * between(rng, h1, h2)) : cap(new Date(from.getTime() + 3600_000 * between(rng, h1, h2)), slack));
    const reviewStart = step(submitted, 2, 30, 50);
    if (status !== 'submitted') history.push(ev('submitted', 'in_review', reviewStart, manager, 'manager'));
    let last = reviewStart;
    if (a.returnedBefore || status === 'returned') {
      const ret = step(reviewStart, 1, 20, 40);
      history.push(ev('in_review', 'returned', ret, manager, 'manager', a.returnNote ?? "Topilmalarni tuzatib, qayta yuboring", a.returnCells));
      returnCount = 1;
      last = ret;
      if (status !== 'returned') {
        const redraft = step(ret, 0.2, 2, 30);
        const re = step(redraft, 2, 30, 20);
        history.push(ev('returned', 'draft', redraft, akm, 'akm'));
        history.push(ev('draft', 'submitted', re, akm, 'akm', 'Tuzatildi'));
        const rev2 = step(re, 1, 5, 10);
        history.push(ev('submitted', 'in_review', rev2, manager, 'manager'));
        submittedAt = isoTz(re);
        last = rev2;
      }
    }
    if (status === 'accepted') {
      const acc = step(last, 1, 40, 2);
      history.push(ev('in_review', 'accepted', acc, manager, 'manager'));
      acceptedAt = isoTz(acc);
    }
  }
  if (status === 'missed') history.push(ev('not_started', 'missed', deadline, 'Tizim', 'manager', "Muddat o'tdi — hisobot yuborilmagan"));
  const finalStatus: SubmissionStatus = status === 'in_review' && history.at(-1)?.to === 'submitted' ? 'submitted' : status;
  return {
    id: `sub-${campaign.id}-${org.id}-${template.code}`,
    campaignId: campaign.id,
    orgId: org.id,
    templateId: template.id,
    templateVersion: template.version,
    status: finalStatus,
    values: {},
    comments: [],
    attachments: [],
    findings: [],
    justifications: [],
    score: emptyScore(),
    submittedAt,
    acceptedAt,
    returnCount,
    lateDays: a.late,
    history,
    versions: [],
    updatedAt: history.at(-1)?.at ?? campaign.opensAt,
    gen: { errors: a.errors, fill: a.fill },
  };
}

/* ───────────────────────── dunyo ───────────────────────── */

export function buildWorld(nowDate = new Date()): World {
  const { regions, orgs, genOrgs } = buildOrgs();
  const templates = seedTemplates();
  registerTemplates(templates);
  const settings = seedScoringSettings();
  const byCode = new Map(templates.map((t) => [t.code, t]));
  const monitored = orgs.filter((o) => o.level !== 'national');

  const campaigns: Campaign[] = [];
  const submissions: SubmissionRecord[] = [];
  const latePolicy = { ...settings.late };

  // tarix: yopilgan choraklik e'lonlar
  for (const h of historyCampaigns()) {
    const c: Campaign = {
      id: h.id,
      title: suggestCampaignTitle(h.period),
      period: h.period,
      templateIds: h.codes.map((code) => ({ templateId: byCode.get(code)!.id, version: 1 })),
      audience: { levels: ['region', 'district'] },
      opensAt: h.opens,
      deadline: h.deadline,
      reminders: [3, 1],
      latePolicy,
      status: 'closed',
      extensions: [],
      createdAt: h.opens,
      createdBy: 'u-manager',
      publishedAt: h.opens,
      closedAt: isoTz(addDays(new Date(h.deadline), 20)),
      scoringSnapshot: settings,
    };
    campaigns.push(c);
    const missed = new Set(shuffle(rngFor(h.id, 'missed'), monitored.filter((o) => o.level === 'district').map((o) => o.id)).slice(0, intBetween(rngFor(h.id, 'mc'), 2, 3)));
    for (const org of monitored) {
      const orng = rngFor(h.id, org.id);
      const late = orng() < 0.08 ? intBetween(orng, 1, 4) : undefined;
      const returned = orng() < 0.07;
      for (const code of h.codes) {
        const trng = rngFor(h.id, org.id, code);
        const isMissed = missed.has(org.id);
        submissions.push(
          buildSubmission({
            campaign: c,
            org,
            template: byCode.get(code)!,
            status: isMissed ? 'missed' : 'accepted',
            errors: isMissed ? [] : pickErrors(trng, code, 0.15, false),
            fill: isMissed ? 0 : undefined,
            now: nowDate,
            rng: trng,
            late,
            returnedBefore: returned && code === 'J1',
          }),
        );
      }
    }
  }

  // joriy e'lon: 2026-yil 1-yarim yillik, muddat — bugundan +5 kun
  const today = startOfDay(nowDate);
  const current: Campaign = {
    id: CURRENT_CAMPAIGN_ID,
    title: suggestCampaignTitle('2026-H1'),
    period: '2026-H1',
    templateIds: HALF_YEAR.map((code) => ({ templateId: byCode.get(code)!.id, version: 1 })),
    audience: { levels: ['region', 'district'] },
    opensAt: isoTz(at(subDays(today, 14), 9)),
    deadline: isoTz(at(addDays(today, 5), 18)),
    reminders: [3, 1],
    latePolicy,
    status: 'published',
    extensions: [],
    createdAt: isoTz(at(subDays(today, 16), 11)),
    createdBy: 'u-manager',
    publishedAt: isoTz(at(subDays(today, 14), 9)),
    scoringSnapshot: settings,
  };
  campaigns.push(current);

  for (const org of monitored) {
    const group = orgGroup(org.id);
    const orng = rngFor(org.id, 'cur');
    const returnedCodes = new Set(shuffle(orng, HALF_YEAR).slice(0, intBetween(orng, 1, 2)));
    for (const code of HALF_YEAR) {
      const trng = rngFor(CURRENT_CAMPAIGN_ID, org.id, code);
      const template = byCode.get(code)!;
      let status: SubmissionStatus;
      let errors: ErrorKind[] = [];
      let fill: number | undefined;
      let returnNote: string | undefined;
      let returnCells: string[] | undefined;
      if (org.id === SAMPLE_ORG_ID) {
        status = SAMPLE_PLAN[code];
        if (code === 'J3') {
          returnNote = "9.1.4 Bibliografik obzor (masofadan): yarim yillik qiymat 2-chorakdan kichik. Tekshirib, qayta yuboring.";
          returnCells = ['9.1.4/masofa'];
        }
      } else if (org.id === KOSONSOY_ID) {
        const p = KOSONSOY_PLAN[code];
        status = p.status;
        errors = p.errors ?? [];
        fill = p.fill;
        if (status === 'returned') {
          returnNote = "Havolalar noto'g'ri formatda — https:// bilan to'liq manzil kiriting.";
          returnCells = ['1/link'];
        }
      } else {
        switch (group) {
          case 'accepted':
            status = 'accepted';
            break;
          case 'in_review':
            status = pick(trng, ['accepted', 'in_review', 'in_review', 'submitted'] as const);
            break;
          case 'returned':
            status = returnedCodes.has(code) ? 'returned' : pick(trng, ['accepted', 'in_review'] as const);
            break;
          case 'draft':
            status = trng() < 0.6 ? 'draft' : pick(trng, ['submitted', 'accepted'] as const);
            if (status === 'draft') fill = Math.round(between(trng, 0.3, 0.9) * 10) / 10;
            break;
          default:
            status = 'not_started';
            fill = 0;
        }
        errors = pickErrors(trng, code, status === 'returned' ? 1 : 0.2, status === 'draft');
        if (status === 'returned') returnNote = 'Tekshiruv topilmalarini tuzating va qayta yuboring.';
      }
      submissions.push(
        buildSubmission({
          campaign: current,
          org,
          template,
          status,
          errors,
          fill,
          now: nowDate,
          rng: trng,
          returnNote,
          returnCells,
          returnedBefore: status === 'accepted' && trng() < 0.08,
        }),
      );
    }
  }

  const notifications = buildNotifications(current, nowDate);
  const moderation: ModerationRequest[] = [
    {
      id: 'mod-1',
      orgId: KOSONSOY_ID,
      field: 'name',
      from: 'Kosonsoy tuman axborot-kutubxona markazi',
      to: "Kosonsoy tumani axborot-kutubxona markazi",
      requestedBy: 'u-kosonsoy',
      requestedAt: isoTz(subDays(nowDate, 2)),
      status: 'pending',
    },
    {
      id: 'mod-2',
      orgId: 'org-d-fa-03',
      field: 'profile.stir',
      from: '205118734',
      to: '205118743',
      requestedBy: 'AKM xodimi',
      requestedAt: isoTz(subDays(nowDate, 1)),
      status: 'pending',
    },
    {
      id: 'mod-3',
      orgId: 'org-r-sa',
      field: 'shortName',
      from: 'Samarqand AKM',
      to: 'Samarqand viloyat AKM',
      requestedBy: 'AKM xodimi',
      requestedAt: isoTz(subDays(nowDate, 6)),
      status: 'approved',
      decidedAt: isoTz(subDays(nowDate, 5)),
      decidedBy: 'Karimova N.O.',
    },
  ];

  return {
    now: isoTz(nowDate),
    regions,
    orgs,
    genOrgs,
    users: DEMO_USERS,
    templates,
    campaigns,
    submissions,
    settings,
    notifications,
    moderation,
  };
}

function buildNotifications(current: Campaign, now: Date): AppNotification[] {
  const n = (x: Omit<AppNotification, 'read'> & { read?: boolean }): AppNotification => ({ read: false, ...x });
  return [
    n({ id: 'n1', userRole: 'akm', kind: 'campaign_published', title: "Yangi hisobot yuborish", body: `${current.title} yuborildi. 9 ta shakl.`, at: current.publishedAt!, href: '/akm/reports', read: true }),
    n({ id: 'n2', userRole: 'akm', orgId: SAMPLE_ORG_ID, kind: 'report_returned', title: 'Hisobot qaytarildi: Jadval-3', body: "9.1.4 Bibliografik obzor (masofadan): yarim yillik qiymat 2-chorakdan kichik.", at: isoTz(subDays(now, 2)), href: '/akm/reports' }),
    n({ id: 'n3', userRole: 'akm', orgId: SAMPLE_ORG_ID, kind: 'report_accepted', title: 'Hisobot qabul qilindi: Jadval-1', body: "Ma'lumotlar tasdiqlandi", at: isoTz(subDays(now, 3)), href: '/akm/reports' }),
    n({ id: 'n4', userRole: 'akm', kind: 'deadline_soon', title: 'Muddatga 5 kun qoldi', body: `${current.title} — topshirish muddati yaqinlashmoqda.`, at: isoTz(subDays(now, 0)), href: '/akm/dashboard' }),
    n({ id: 'n5', userRole: 'akm', orgId: KOSONSOY_ID, kind: 'report_returned', title: 'Hisobot qaytarildi: Jadval-5', body: "Havolalar noto'g'ri formatda — https:// bilan to'liq manzil kiriting.", at: isoTz(subDays(now, 1)), href: '/akm/reports' }),
    n({ id: 'n6', userRole: 'akm', orgId: KOSONSOY_ID, kind: 'profile_approved', title: "Profil o'zgarishi kutilmoqda", body: "Tashkilot nomini o'zgartirish so'rovi boshqaruvchiga yuborildi.", at: isoTz(subDays(now, 2)), href: '/akm/profile', read: true }),
    n({ id: 'm1', userRole: 'manager', kind: 'report_received', title: 'Yangi hisobot keldi', body: 'Nodirabegim AKM — Jadval-10 yuborildi.', at: isoTz(subDays(now, 1)), href: '/manager/inbox' }),
    n({ id: 'm2', userRole: 'manager', kind: 'moderation_request', title: "Moderatsiya so'rovi", body: "Kosonsoy TAKM: tashkilot nomini o'zgartirish.", at: isoTz(subDays(now, 2)), href: '/manager/organizations?tab=moderation' }),
    n({ id: 'm3', userRole: 'manager', kind: 'justification_received', title: 'Asoslash izohi keldi', body: 'Ogohlantirish uchun AKM izoh yubordi.', at: isoTz(subDays(now, 1)), href: '/manager/inbox' }),
    n({ id: 'm4', userRole: 'manager', kind: 'moderation_request', title: "Moderatsiya so'rovi", body: "Farg'ona viloyati: STIR o'zgarishi.", at: isoTz(subDays(now, 1)), href: '/manager/organizations?tab=moderation' }),
    n({ id: 'l1', userRole: 'leader', kind: 'reminder', title: 'Hisobot intizomi', body: `${current.title}: muddatga 5 kun qoldi.`, at: isoTz(now), href: '/leader/dashboard' }),
  ];
}
