import type { Organization } from '@/types';

interface Check {
  label: string;
  weight: number;
  ok: (o: Organization) => boolean;
}

const CHECKS: Check[] = [
  { label: "to'liq nomi", weight: 1, ok: (o) => Boolean(o.profile.fullName) },
  { label: 'STIR', weight: 1, ok: (o) => Boolean(o.profile.stir) },
  { label: 'rahbar', weight: 1, ok: (o) => Boolean(o.profile.director.fullName) },
  { label: 'rahbar surati', weight: 1, ok: (o) => Boolean(o.profile.director.photoUrl) },
  { label: 'telefon', weight: 1, ok: (o) => o.profile.contacts.phones.length > 0 },
  { label: 'manzil', weight: 1, ok: (o) => Boolean(o.profile.address.street) },
  { label: 'lokatsiya', weight: 1.5, ok: (o) => Boolean(o.profile.location) },
  { label: 'rasm', weight: 1.5, ok: (o) => o.profile.photos.length > 0 },
  { label: 'ish vaqti', weight: 1, ok: (o) => o.profile.workingHours.length > 0 },
  { label: 'bino ma\'lumotlari', weight: 1, ok: (o) => Boolean(o.profile.building.areaM2 && o.profile.building.seats) },
  { label: 'ijtimoiy tarmoq', weight: 1, ok: (o) => Object.values(o.profile.social).some(Boolean) },
];

export function profileCompleteness(o: Organization): { pct: number; missing: string[] } {
  const total = CHECKS.reduce((s, c) => s + c.weight, 0);
  const got = CHECKS.filter((c) => c.ok(o));
  return {
    pct: Math.round((got.reduce((s, c) => s + c.weight, 0) / total) * 100),
    missing: CHECKS.filter((c) => !c.ok(o)).map((c) => c.label),
  };
}
