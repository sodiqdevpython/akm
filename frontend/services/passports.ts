/**
 * Hudud (viloyat, tuman) va AKM pasportlari — backend `docs/passport-spec.md`.
 *
 * DRF rejimida — `/api/passports/…`; lokal (demo) rejimda pasport qiymatlari yo'q: viloyatlar va AKMlar ro'yxati do'kondan
 * yig'iladi, `blocks` bo'sh bo'ladi.
 */

import type { Organization, Region } from '@/types';
import { dbStore } from './dbStore';
import * as drf from './drf';

export type PassportKind = 'region' | 'district' | 'organization';
export type FieldKind = 'int' | 'decimal' | 'flag' | 'formula' | 'system';
export type PassportValue = number | boolean | null;

export interface PassportField {
  key: string;
  label: string;
  kind: FieldKind;
  unit: string;
  value: PassportValue;
  /** avtomatik qiymat (hisobot, bino ma'lumotlari, «Xodimlar», quyi darajalar yig'indisi) */
  auto: PassportValue;
  source: 'manual' | 'report' | 'building' | 'staff' | 'profile' | 'sum' | 'registry' | 'formula' | null;
  /** qiymati bor AKMlar / jami AKMlar */
  filled: number;
  total: number;
  formula: string | null;
  editable: boolean;
}

export interface PassportBlock {
  key: string;
  title: string;
  fields: PassportField[];
}

export interface PassportSummary {
  population: number | null;
  fund: number | null;
  users: number | null;
  computers: number | null;
  area: number | null;
}

export interface PassportOrg {
  id: string;
  name: string;
  shortName: string;
  type: string;
  level: Organization['level'];
  sigla: string | null;
  regionId: string;
  districtId: string | null;
  districtName: string | null;
  address: string;
  location: { lat: number; lng: number } | null;
  mapUrl: string | null;
  summary: PassportSummary;
}

export interface PassportDistrict {
  id: string;
  name: string;
  orgIds: string[];
  summary: PassportSummary;
}

/** AKMning «ma'lumotlar to'g'ri» tasdig'i; `current: false` — keyin boshqa kishi o'zgartirgan, qayta tasdiqlash kerak */
export interface Confirmation {
  confirmedAt: string;
  confirmedBy: string;
  current: boolean;
}

export interface Passport {
  kind: PassportKind;
  id: string;
  name: string;
  region: { id: string; code: string; name: string; shortName: string };
  district: { id: string; name: string } | null;
  version: number;
  updatedAt: string | null;
  updatedBy: string | null;
  /** faqat AKM pasportida */
  confirmation: Confirmation | null;
  blocks: PassportBlock[];
  districts: PassportDistrict[];
  organizations: PassportOrg[];
}

export interface RegionCard {
  id: string;
  code: string;
  name: string;
  shortName: string;
  orgCount: number;
  districtCount: number;
  locatedCount: number;
  summary: PassportSummary;
}

export interface PassportRegions {
  regions: RegionCard[];
  organizations: PassportOrg[];
}

/* ───────────── id'lar: backendda butun son, ilovada — matn ───────────── */

/* eslint-disable @typescript-eslint/no-explicit-any */
const id = (v: unknown) => String(v);
const optional = (v: unknown) => (v === null || v === undefined ? null : String(v));

const toOrg = (o: any): PassportOrg => ({ ...o, id: id(o.id), regionId: id(o.regionId), districtId: optional(o.districtId) });

const toPassport = (p: any): Passport => ({
  ...p,
  id: id(p.id),
  region: { ...p.region, id: id(p.region.id) },
  district: p.district ? { ...p.district, id: id(p.district.id) } : null,
  districts: p.districts.map((d: any) => ({ ...d, id: id(d.id), orgIds: d.orgIds.map(id) })),
  organizations: p.organizations.map(toOrg),
});

/* ───────────── lokal (demo) rejim ───────────── */

const NOTHING: PassportSummary = { population: null, fund: null, users: null, computers: null, area: null };

function localOrg(o: Organization): PassportOrg {
  const p = o.profile;
  return {
    id: o.id,
    name: o.name,
    shortName: o.shortName,
    type: o.type,
    level: o.level,
    sigla: null,
    regionId: o.regionId,
    // demo'da har tuman AKM — alohida hudud
    districtId: o.level === 'district' ? o.id : null,
    districtName: o.level === 'district' ? o.shortName.replace(/\s+(TAKM|SHAKM|AKM)$/, '') : null,
    address: p.address.street || p.address.district || '',
    location: p.location ?? null,
    mapUrl: null,
    summary: { ...NOTHING, population: p.population ?? null },
  };
}

function localOrgs(match: (o: Organization) => boolean): PassportOrg[] {
  return Object.values(dbStore.getState().orgs)
    .filter((o) => o.level !== 'national' && o.status === 'active' && match(o))
    .sort((a, b) => Number(a.level !== 'region') - Number(b.level !== 'region') || a.shortName.localeCompare(b.shortName, 'uz'))
    .map(localOrg);
}

function localRegion(r: Region | undefined): Passport['region'] {
  return { id: r?.id ?? '', code: r?.id ?? '', name: r?.name ?? '', shortName: r?.shortName ?? '' };
}

function localRegions(): PassportRegions {
  const organizations = localOrgs(() => true);
  return {
    organizations,
    regions: dbStore.getState().regions.map((r) => {
      const own = organizations.filter((o) => o.regionId === r.id);
      return {
        ...localRegion(r),
        orgCount: own.length,
        districtCount: own.filter((o) => o.districtId).length,
        locatedCount: own.filter((o) => o.location).length,
        summary: { ...NOTHING, population: r.population || null },
      };
    }),
  };
}

function localPassport(kind: PassportKind, target: string): Passport {
  const { orgs, regions } = dbStore.getState();
  const org = kind === 'region' ? undefined : orgs[target];
  const region = regions.find((r) => r.id === (org?.regionId ?? target));
  if (!region || (kind !== 'region' && !org)) throw new Error('Topilmadi');
  const organizations = org ? [localOrg(org)] : localOrgs((o) => o.regionId === region.id);
  const district = org && org.level === 'district' ? { id: org.id, name: organizations[0].districtName ?? org.shortName } : null;
  return {
    kind,
    id: target,
    name: kind === 'region' ? region.name : kind === 'district' ? (district?.name ?? '') : (org?.name ?? ''),
    region: localRegion(region),
    district,
    version: 0,
    updatedAt: null,
    updatedBy: null,
    confirmation: null,
    blocks: [],
    districts: org ? [] : organizations.filter((o) => o.districtId).map((o) => ({ id: o.id, name: o.districtName ?? o.shortName, orgIds: [o.id], summary: o.summary })),
    organizations,
  };
}

/* ───────────── so'rovlar ───────────── */

export async function fetchRegions(): Promise<PassportRegions> {
  if (!drf.DRF_ENABLED) return localRegions();
  const data = (await drf.fetchPassportRegions()) as any;
  return { regions: data.regions.map((r: any) => ({ ...r, id: id(r.id) })), organizations: data.organizations.map(toOrg) };
}

export async function fetchPassport(kind: PassportKind, target: string): Promise<Passport> {
  if (!drf.DRF_ENABLED) return localPassport(kind, target);
  return toPassport(await drf.fetchPassport(kind, target));
}

/**
 * Faqat o'zgargan maydonlar; `null` — qo'lda kiritilgani olib tashlanadi (avtomatik qiymatga qaytadi).
 * `confirmed` — AKM to'g'riligini tasdiqladi (AKM uchun majburiy).
 */
export async function savePassport(kind: PassportKind, target: string, version: number, values: Record<string, PassportValue>, confirmed = false): Promise<Passport> {
  return toPassport(await drf.updatePassport(kind, target, { version, values, ...(confirmed ? { confirmed } : {}) }));
}

/** AKM: o'z tashkiloti ma'lumotlari to'g'riligini tasdiqlash */
export async function confirmOrganization(target: string): Promise<void> {
  if (drf.DRF_ENABLED) await drf.confirmOrganization(target);
}
