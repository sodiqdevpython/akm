'use client';

// A6. Kutubxona profili — Trendora "Settings" uslubi: chapda vertikal tablar, o'ngda bo'limlar (sarlavha/izoh chapda,
// maydonlar o'ngda), tepada Bekor qilish / Saqlash. "Muhim" maydonlar (nomi, turi, yuqori tashkilot, STIR)
// boshqaruvchi moderatsiyasiga ketadi; qolganlari darhol saqlanadi.

import { cloneElement, isValidElement, useId, useMemo, useRef, useState, type KeyboardEvent, type ReactElement, type ReactNode } from 'react';
import {
  Building,
  CheckCircle2,
  Circle,
  Clock,
  History,
  ImagePlus,
  Images,
  Info,
  Landmark,
  Loader2,
  MapPin,
  Phone,
  Plus,
  Save,
  Share2,
  ShieldCheck,
  Star,
  Trash2,
  Truck,
  Upload,
  UserRound,
} from 'lucide-react';
import { toast } from 'sonner';
import { z } from '@/lib/zod';
import type { Organization } from '@/types';
import { cn } from '@/lib/utils';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Switch } from '@/components/ui/switch';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { UzMap } from '@/components/map/UzMap';
import { StoredImg } from '@/components/common/StoredImg';
import { FileStoreError, storeImage } from '@/services/fileStore';
import { orgsApi } from '@/services/api';
import { confirmOrganization } from '@/services/passports';
import { useDb } from '@/services/store';
import { useRegions } from '@/services/hooks';
import { fmtDate, fmtDateTime } from '@/lib/format';
import { Callout } from '@/components/common/visual';
import { BuildingData } from '@/components/profile/BuildingData';

const MODERATED = new Set(['name', 'shortName', 'type', 'parentId', 'profile.stir', 'profile.fullName']);

const TRACKED = [
  'name',
  'shortName',
  'type',
  'profile.fullName',
  'profile.stir',
  'profile.foundedYear',
  'profile.director',
  'profile.address',
  'profile.location',
  'profile.contacts',
  'profile.workingHours',
  'profile.photos',
  'profile.building',
  'profile.social',
  'profile.mobilePoints',
] as const;

const urlOrEmpty = z.union([z.literal(''), z.string().url("To'liq havola kiriting (https://…)")]).optional();
const schema = z.object({
  stir: z.union([z.literal(''), z.string().regex(/^\d{9}$/, "STIR 9 ta raqamdan iborat bo'lishi kerak")]).optional(),
  email: z.union([z.literal(''), z.string().email("E-mail noto'g'ri")]).optional(),
  phones: z.array(z.string().regex(/^\+998[\s()\d-]{9,}$/, 'Telefon +998 bilan boshlanishi kerak')),
  social: z.record(z.string(), urlOrEmpty),
});

function getPath(o: unknown, path: string): unknown {
  return path.split('.').reduce<unknown>((acc, k) => (acc as Record<string, unknown> | undefined)?.[k], o);
}

export type SectionId = 'basic' | 'director' | 'address' | 'contacts' | 'photos' | 'building' | 'social' | 'points' | 'history';

export const SECTIONS: { id: SectionId; label: string; description: string; icon: ReactNode; done?: (o: Organization) => boolean }[] = [
  { id: 'basic', label: 'Asosiy', description: "Tashkilotning rasmiy nomi, turi va identifikatsiya ma'lumotlari.", icon: <Landmark />, done: (o) => Boolean(o.profile.fullName && o.profile.stir) },
  { id: 'director', label: 'Rahbar', description: "Tashkilot rahbari, uning aloqa ma'lumotlari va surati.", icon: <UserRound />, done: (o) => Boolean(o.profile.director.fullName && o.profile.director.photoUrl) },
  { id: 'address', label: 'Manzil va lokatsiya', description: 'Pochta manzili va xaritadagi aniq joylashuv.', icon: <MapPin />, done: (o) => Boolean(o.profile.address.street && o.profile.location) },
  { id: 'contacts', label: 'Aloqa va ish vaqti', description: 'Telefon, e-mail, veb-sayt va haftalik ish jadvali.', icon: <Phone />, done: (o) => o.profile.contacts.phones.length > 0 && o.profile.workingHours.length > 0 },
  { id: 'photos', label: 'Suratlar', description: 'Kutubxona binosi va zallari suratlari (10 tagacha).', icon: <Images />, done: (o) => o.profile.photos.length > 0 },
  { id: 'building', label: 'Bino va jihozlar', description: "Maydon, o'quv zallari, o'rindiqlar va texnik jihozlar.", icon: <Building />, done: (o) => Boolean(o.profile.building.areaM2 && o.profile.building.seats) },
  { id: 'social', label: 'Ijtimoiy tarmoqlar', description: 'Rasmiy sahifalar va kanallar havolalari.', icon: <Share2 />, done: (o) => Object.values(o.profile.social).some(Boolean) },
  { id: 'points', label: "Ko'chma punktlar", description: "Ko'chma kutubxona punktlari va filiallar ro'yxati.", icon: <Truck /> },
  { id: 'history', label: "O'zgarishlar tarixi", description: "Profil maydonlaridagi oxirgi o'zgarishlar va moderatsiya qarorlari.", icon: <History /> },
];
const SECTION = Object.fromEntries(SECTIONS.map((x) => [x.id, x])) as Record<SectionId, (typeof SECTIONS)[number]>;

/** Xato kalitidan tegishli bo'limni topish (saqlashda xatoli tabga o'tish uchun) */
function sectionOfError(key: string): SectionId {
  if (key === 'stir') return 'basic';
  if (key.startsWith('social')) return 'social';
  return 'contacts';
}

export function ProfileEditor({
  org,
  readOnly,
  bypassModeration,
  compactNav,
  section,
  onSection,
  confirm,
  onSaved,
}: {
  org: Organization;
  readOnly?: boolean;
  bypassModeration?: boolean;
  /** tor konteynerda (tashkilotlar reestri) — chap navigatsiya o'rniga gorizontal tablar */
  compactNav?: boolean;
  /** bo'lim tashqaridan (sahifa tablaridan) tanlanadi — ichki navigatsiya chizilmaydi */
  section?: SectionId;
  /** saqlashda xato topilsa — xatoli bo'limga o'tish */
  onSection?: (id: SectionId) => void;
  /** AKM: saqlashdan oldin to'g'rilikni tasdiqlaydi */
  confirm?: () => Promise<boolean>;
  /** saqlangach (AKMda — tasdiq holatini yangilash uchun) */
  onSaved?: () => void;
}) {
  const [draft, setDraft] = useState<Organization>(() => structuredClone(org));
  const [busy, setBusy] = useState(false);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const moderation = useDb((s) => s.moderation);
  const users = useDb((s) => s.users);
  // ba'zi so'rovlarda muallif foydalanuvchi id'si sifatida saqlangan — ism-sharifga aylantiramiz
  const who = (v?: string) => (v ? (users.find((u) => u.id === v)?.fullName ?? v) : v);
  const orgs = useDb((s) => s.orgs);
  const regions = useRegions();
  const pending = moderation.filter((m) => m.orgId === org.id && m.status === 'pending');
  const pendingFields = new Set(pending.map((p) => p.field as string));
  const [own, setOwn] = useState<SectionId>('basic');
  const active = section ?? own;
  const setActive = (id: SectionId) => {
    setOwn(id);
    onSection?.(id);
  };
  // «Bino» ma'lumotlari birinchi ochilgandan keyin boshqa tabda ham joyida turadi — saqlanmagan tahrir yo'qolmasin
  const [buildingOpened, setBuildingOpened] = useState(false);
  if (active === 'building' && !buildingOpened) setBuildingOpened(true);
  const tabsId = useId();
  // tablar: o'q tugmalari, Home/End — fokus va tanlov birga ko'chadi
  const onTabKey = (e: KeyboardEvent<HTMLElement>) => {
    const i = SECTIONS.findIndex((x) => x.id === active);
    const next =
      e.key === 'ArrowDown' || e.key === 'ArrowRight' ? (i + 1) % SECTIONS.length : e.key === 'ArrowUp' || e.key === 'ArrowLeft' ? (i - 1 + SECTIONS.length) % SECTIONS.length : e.key === 'Home' ? 0 : e.key === 'End' ? SECTIONS.length - 1 : -1;
    if (next < 0) return;
    e.preventDefault();
    const id = SECTIONS[next].id;
    setActive(id);
    document.getElementById(`${tabsId}-tab-${id}`)?.focus();
  };

  const [base, setBase] = useState(org);
  if (base !== org) {
    setBase(org);
    setDraft(structuredClone(org));
  }

  const changed = useMemo(() => TRACKED.filter((p) => JSON.stringify(getPath(draft, p)) !== JSON.stringify(getPath(org, p))), [draft, org]);
  const set = (fn: (d: Organization) => void) =>
    setDraft((d) => {
      const n = structuredClone(d);
      fn(n);
      return n;
    });

  const save = async () => {
    const res = schema.safeParse({
      stir: draft.profile.stir ?? '',
      email: draft.profile.contacts.email ?? '',
      phones: draft.profile.contacts.phones.filter(Boolean),
      social: Object.fromEntries(Object.entries(draft.profile.social).map(([k, v]) => [k, v ?? ''])),
    });
    if (!res.success) {
      const e: Record<string, string> = {};
      for (const i of res.error.issues) e[i.path.join('.')] = i.message;
      setErrors(e);
      const first = Object.keys(e)[0];
      if (first) setActive(sectionOfError(first));
      toast.error("Formada xatolar bor — belgilangan maydonlarni tekshiring");
      return;
    }
    setErrors({});
    if (confirm && !(await confirm())) return;
    setBusy(true);
    const patch: Record<string, unknown> = {};
    for (const p of changed) patch[p] = getPath(draft, p);
    // muhim maydonlar alohida yo'l bilan
    if (changed.includes('profile.fullName')) patch['profile.fullName'] = draft.profile.fullName;
    if (changed.includes('profile.stir')) patch['profile.stir'] = draft.profile.stir;
    let r: { pending: number };
    try {
      r = await orgsApi.updateProfile(org.id, patch, { bypassModeration });
      if (confirm) await confirmOrganization(org.id);
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Saqlab bo'lmadi", { duration: 8000 });
      return;
    } finally {
      setBusy(false);
    }
    onSaved?.();
    toast.success(r.pending ? `Saqlandi. ${r.pending} ta muhim o'zgarish boshqaruvchi tasdig'ini kutmoqda` : 'Profil saqlandi');
  };
  const reset = () => {
    setDraft(structuredClone(org));
    setErrors({});
  };

  const parent = org.parentId ? orgs[org.parentId] : null;
  const regionName = regions.find((r) => r.id === org.regionId)?.name;
  const errorTabs = new Set(Object.keys(errors).map(sectionOfError));
  const stacked = Boolean(compactNav);
  const sec = SECTION[active];

  return (
    <div className="min-w-0 space-y-5">
      {/* sarlavha: bo'lim nomi + Bekor qilish / Saqlash (Trendora Settings) */}
      <div className="flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
        <div className="min-w-0">
          <h2 className="text-[18px] leading-tight font-semibold tracking-[-0.01em]">{sec.label}</h2>
          <p className="mt-1 text-[14px] text-muted-foreground">{sec.description}</p>
        </div>
        {/* mobilda saqlash pastki suzuvchi panelda; tarix bo'limida (o'zgarish bo'lmasa) amallar kerak emas */}
        {!readOnly && (active !== 'history' || changed.length > 0) && (
          <div className="hidden flex-wrap items-center gap-2.5 md:flex">
            {changed.length > 0 && (
              <span className="inline-flex items-center gap-1.5 text-[13px] text-muted-foreground">
                <span className="size-2 shrink-0 animate-pulse rounded-full bg-[var(--series-3)]" />
                {changed.length} ta saqlanmagan o&apos;zgarish
              </span>
            )}
            <Button variant="outline" onClick={reset} disabled={!changed.length || busy}>
              Bekor qilish
            </Button>
            <Button onClick={save} disabled={!changed.length || busy}>
              {busy ? <Loader2 className="animate-spin" /> : <Save />} Saqlash
            </Button>
          </div>
        )}
      </div>

      {!readOnly &&
        !section &&
        (bypassModeration ? (
          <Callout tone="info" icon={<ShieldCheck />} title="Boshqaruvchi rejimi">
            Siz boshqaruvchi sifatida tahrirlayapsiz — «moderatsiya» belgili maydonlar ham tasdiqsiz, darhol saqlanadi.
          </Callout>
        ) : (
          (active === 'basic' || changed.some((c) => MODERATED.has(c))) && (
            // mobilda maydonlardagi «moderatsiya» belgilari yetarli — eslatma faqat muhim maydon o'zgartirilganda
            <Callout tone="tip" icon={<ShieldCheck />} title="Muhim maydonlar moderatsiyadan o'tadi" className={cn(!changed.some((c) => MODERATED.has(c)) && 'hidden md:flex')}>
              <ModeratedPill /> belgisi qo&apos;yilgan maydonlar (nomi, turi, STIR) boshqaruvchi tasdig&apos;idan keyin o&apos;zgaradi. Qolgan ma&apos;lumotlar «Saqlash» tugmasi bosilishi bilan darhol yangilanadi.
            </Callout>
          )
        ))}

      {section && confirm && !readOnly && active !== 'history' && (
        <Callout tone="tip" icon={<ShieldCheck />} title="Bu bo'limdagi o'zgarishlar boshqaruvchi tasdig'idan keyin kuchga kiradi">
          {active === 'building' ? "Pastdagi «Qo'shimcha maydonlar», «Bino ma'lumotlari» va savolnoma esa saqlanishi bilan yangilanadi." : 'Pasportdagi raqamlar esa saqlanishi bilan yangilanadi.'}
        </Callout>
      )}

      {pending.length > 0 && (
        <Callout tone="warning" icon={<Clock />} title={`Tasdiqlash kutilmoqda (${pending.length})`}>
          <span className="mt-1 flex flex-col gap-0.5">
            {pending.map((p) => (
              <span key={p.id}>
                <b className="font-medium">{fieldLabel(p.field)}:</b> «{String(p.from ?? '—')}» → «{String(p.to)}»
              </span>
            ))}
          </span>
        </Callout>
      )}

      <div className={cn('min-w-0 overflow-hidden rounded-2xl border bg-card shadow-[var(--shadow-card)]', !compactNav && !section && 'lg:grid lg:grid-cols-[232px_minmax(0,1fr)]')}>
        {/* bo'limlar (vertikal tablar) */}
        {!section && (
          <nav className={cn('min-w-0 border-b p-3', !compactNav && 'lg:border-r lg:border-b-0 lg:p-4')} aria-label="Profil bo'limlari">
            <ul
              className={cn('-mx-1 flex gap-1 overflow-x-auto px-1 pb-0.5', !compactNav && 'lg:mx-0 lg:flex-col lg:overflow-visible lg:px-0 lg:pb-0')}
              role="tablist"
              aria-orientation={compactNav ? 'horizontal' : 'vertical'}
              onKeyDown={onTabKey}
            >
              {SECTIONS.map((x) => {
                const isActive = active === x.id;
                const done = x.done?.(draft);
                return (
                  // li — faqat joylashuv uchun; tablist'ning bevosita "bolalari" tab tugmalari bo'lishi kerak
                  <li key={x.id} role="presentation" className="shrink-0">
                    <button
                      type="button"
                      role="tab"
                      id={`${tabsId}-tab-${x.id}`}
                      aria-selected={isActive}
                      aria-controls={`${tabsId}-panel`}
                      tabIndex={isActive ? 0 : -1}
                      onClick={() => setActive(x.id)}
                      className={cn(
                        'flex w-full items-center gap-2.5 rounded-[10px] border border-transparent px-3 py-2 text-left text-[14px] whitespace-nowrap text-muted-foreground transition-colors outline-none hover:bg-secondary hover:text-foreground focus-visible:ring-3 focus-visible:ring-ring/50',
                        isActive && 'border-border bg-secondary font-semibold text-foreground',
                      )}
                    >
                      <span className={cn('min-w-0 flex-1 truncate', !compactNav && 'lg:whitespace-normal')}>{x.label}</span>
                      {errorTabs.has(x.id) ? (
                        <Info className="size-4 shrink-0 text-[var(--color-error)]" aria-label="xato bor" />
                      ) : x.done ? (
                        done ? (
                          <CheckCircle2 className="size-4 shrink-0 text-[var(--series-4)]" aria-label="to'ldirilgan" />
                        ) : (
                          <Circle className="size-4 shrink-0 text-[var(--color-text-faint)] opacity-50" aria-label="to'ldirilmagan" />
                        )
                      ) : null}
                    </button>
                  </li>
                );
              })}
            </ul>
          </nav>
        )}

        <div className="min-w-0" {...(section ? {} : { role: 'tabpanel', id: `${tabsId}-panel`, 'aria-labelledby': `${tabsId}-tab-${active}` })}>
          {active === 'basic' && (
            <Block stacked={stacked} title="Tashkilot ma'lumotlari" description="Nomi, turi va STIR o'zgarishi boshqaruvchi tasdig'idan o'tadi.">
              <Grid>
                <Field label="To'liq rasmiy nomi" moderated pending={pendingFields.has('profile.fullName')} className="md:col-span-2">
                  <Input disabled={readOnly} value={draft.profile.fullName} onChange={(e) => set((d) => (d.profile.fullName = e.target.value))} />
                </Field>
                <Field label="Qisqa nomi" moderated pending={pendingFields.has('shortName')}>
                  <Input disabled={readOnly} value={draft.shortName} onChange={(e) => set((d) => (d.shortName = e.target.value))} />
                </Field>
                <Field label="Turi" moderated pending={pendingFields.has('type')}>
                  <Select disabled={readOnly} value={draft.type} onValueChange={(v) => set((d) => (d.type = v as Organization['type']))}>
                    <SelectTrigger className="w-full" aria-label="Turi">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      {['Viloyat AKM', 'Tuman AKM', 'Shahar AKM'].map((t) => (
                        <SelectItem key={t} value={t}>
                          {t}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </Field>
                <Field label="Yuqori tashkilot" moderated>
                  <Input disabled value={parent?.name ?? '—'} />
                </Field>
                <Field label="STIR" moderated pending={pendingFields.has('profile.stir')} error={errors.stir} hint="9 ta raqam">
                  <Input disabled={readOnly} inputMode="numeric" value={draft.profile.stir ?? ''} onChange={(e) => set((d) => (d.profile.stir = e.target.value.replace(/\D/g, '').slice(0, 9)))} />
                </Field>
                <Field label="Tashkil etilgan yili">
                  <Input disabled={readOnly} type="number" value={draft.profile.foundedYear ?? ''} onChange={(e) => set((d) => (d.profile.foundedYear = e.target.value ? Number(e.target.value) : undefined))} />
                </Field>
              </Grid>
            </Block>
          )}

          {active === 'director' && (
            <>
              <Block stacked={stacked} title="Rahbar" description="Hisobotlarda va tashkilot kartochkasida ko'rsatiladi.">
                <div className="flex flex-col gap-5 sm:flex-row">
                  <PhotoPicker url={draft.profile.director.photoUrl} readOnly={readOnly} onChange={(url) => set((d) => (d.profile.director.photoUrl = url))} />
                  <Grid className="flex-1">
                    <Field label="F.I.Sh." className="md:col-span-2">
                      <Input disabled={readOnly} value={draft.profile.director.fullName} onChange={(e) => set((d) => (d.profile.director.fullName = e.target.value))} />
                    </Field>
                    <Field label="Lavozimi">
                      <Input disabled={readOnly} value={draft.profile.director.position} onChange={(e) => set((d) => (d.profile.director.position = e.target.value))} />
                    </Field>
                    <Field label="Tayinlangan sana">
                      <Input disabled={readOnly} type="date" value={draft.profile.director.appointedAt ?? ''} onChange={(e) => set((d) => (d.profile.director.appointedAt = e.target.value))} />
                    </Field>
                    <Field label="Telefon">
                      <Input disabled={readOnly} value={draft.profile.director.phone ?? ''} onChange={(e) => set((d) => (d.profile.director.phone = e.target.value))} />
                    </Field>
                    <Field label="E-mail">
                      <Input disabled={readOnly} value={draft.profile.director.email ?? ''} onChange={(e) => set((d) => (d.profile.director.email = e.target.value))} />
                    </Field>
                  </Grid>
                </div>
              </Block>
              {draft.profile.directorHistory.length > 0 && (
                <Block stacked={stacked} title="Rahbarlar tarixi" description="Avvalgi rahbarlar va ularning faoliyat davri.">
                  <ul className="divide-y rounded-xl border">
                    {draft.profile.directorHistory.map((h) => (
                      <li key={h.fullName + h.from} className="flex flex-wrap items-center justify-between gap-x-3 gap-y-0.5 px-4 py-3 text-[14px]">
                        <span className="font-medium">{h.fullName}</span>
                        <span className="text-[13px] text-muted-foreground tabular">
                          {fmtDate(h.from)} — {h.to ? fmtDate(h.to) : 'hozirgacha'}
                        </span>
                      </li>
                    ))}
                  </ul>
                </Block>
              )}
            </>
          )}

          {active === 'address' && (
            <>
              <Block stacked={stacked} title="Manzil" description="Tashkilotning pochta manzili.">
                <Grid>
                  <Field label="Viloyat">
                    <Input disabled value={regionName ?? ''} />
                  </Field>
                  <Field label="Tuman / shahar">
                    <Input disabled={readOnly} value={draft.profile.address.district} onChange={(e) => set((d) => (d.profile.address.district = e.target.value))} />
                  </Field>
                  <Field label="Ko'cha, uy">
                    <Input disabled={readOnly} value={draft.profile.address.street} onChange={(e) => set((d) => (d.profile.address.street = e.target.value))} />
                  </Field>
                  <Field label="Mo'ljal">
                    <Input disabled={readOnly} value={draft.profile.address.landmark ?? ''} onChange={(e) => set((d) => (d.profile.address.landmark = e.target.value))} />
                  </Field>
                </Grid>
              </Block>
              <Block stacked={stacked} title="Xaritadagi joylashuv" description={readOnly ? 'Tashkilotning xaritadagi nuqtasi.' : "Xaritani bosib pin qo'ying yoki koordinatalarni qo'lda kiriting."}>
                <div className="min-w-0 overflow-hidden rounded-xl border bg-[var(--color-subtle)] p-2">
                  <UzMap
                    regions={regions}
                    focusRegion={org.regionId}
                    fill={(id) => (id === org.regionId ? 'var(--color-primary-soft)' : undefined)}
                    pins={draft.profile.location ? [{ id: 'me', ...draft.profile.location, label: org.shortName }] : []}
                    onMapClick={readOnly ? undefined : (lat, lng) => set((d) => (d.profile.location = { lat, lng }))}
                    height={300}
                    labels={false}
                  />
                </div>
                <Grid className="mt-4">
                  <Field label="Kenglik (lat)">
                    <Input disabled={readOnly} type="number" step="0.0001" value={draft.profile.location?.lat ?? ''} onChange={(e) => set((d) => (d.profile.location = { lat: Number(e.target.value), lng: d.profile.location?.lng ?? 0 }))} />
                  </Field>
                  <Field label="Uzunlik (lng)">
                    <Input disabled={readOnly} type="number" step="0.0001" value={draft.profile.location?.lng ?? ''} onChange={(e) => set((d) => (d.profile.location = { lat: d.profile.location?.lat ?? 0, lng: Number(e.target.value) }))} />
                  </Field>
                </Grid>
                {draft.profile.location && !readOnly && (
                  <Button variant="outline" size="sm" className="mt-3" onClick={() => set((d) => (d.profile.location = undefined))}>
                    <MapPin /> Pinni olib tashlash
                  </Button>
                )}
              </Block>
            </>
          )}

          {active === 'contacts' && (
            <>
              <Block stacked={stacked} title="Aloqa ma'lumotlari" description="Fuqarolar va boshqaruvchi siz bilan shu orqali bog'lanadi.">
                <Grid>
                  <Field label="Telefonlar" hint="Bir nechta raqamni vergul bilan ajrating" error={Object.entries(errors).find(([k]) => k.startsWith('phones'))?.[1]} className="md:col-span-2">
                    <Input
                      disabled={readOnly}
                      placeholder="+998 …"
                      value={draft.profile.contacts.phones.join(', ')}
                      onChange={(e) => set((d) => (d.profile.contacts.phones = e.target.value.split(',').map((x) => x.trim()).filter(Boolean)))}
                    />
                  </Field>
                  <Field label="E-mail" error={errors.email}>
                    <Input disabled={readOnly} value={draft.profile.contacts.email ?? ''} onChange={(e) => set((d) => (d.profile.contacts.email = e.target.value))} />
                  </Field>
                  <Field label="Veb-sayt">
                    <Input disabled={readOnly} value={draft.profile.contacts.website ?? ''} onChange={(e) => set((d) => (d.profile.contacts.website = e.target.value))} />
                  </Field>
                </Grid>
              </Block>
              <Block stacked={stacked} title="Ish vaqti" description="Dam olish kunini belgilang — vaqt maydonlari o'chiriladi.">
                <div className="overflow-x-auto rounded-xl border">
                  <table className="w-full text-[14px]">
                    <thead className="bg-secondary text-[13px] text-muted-foreground">
                      <tr className="border-b">
                        <th className="px-4 py-2.5 text-left font-medium">Kun</th>
                        <th className="px-2 py-2.5 text-left font-medium">Ochiladi</th>
                        <th className="px-2 py-2.5 text-left font-medium">Yopiladi</th>
                        <th className="px-4 py-2.5 text-left font-medium">Dam olish</th>
                      </tr>
                    </thead>
                    <tbody>
                      {draft.profile.workingHours.map((w, i) => (
                        <tr key={w.day} className={cn('border-b last:border-0', !w.open && 'bg-[var(--color-subtle)] text-muted-foreground')}>
                          <td className="px-4 py-2 font-medium">{w.day}</td>
                          <td className="px-2 py-2">
                            <Input aria-label={`${w.day}: ochiladi`} disabled={readOnly || !w.open} type="time" className="h-8 w-28" value={w.open ?? ''} onChange={(e) => set((d) => (d.profile.workingHours[i].open = e.target.value))} />
                          </td>
                          <td className="px-2 py-2">
                            <Input aria-label={`${w.day}: yopiladi`} disabled={readOnly || !w.open} type="time" className="h-8 w-28" value={w.close ?? ''} onChange={(e) => set((d) => (d.profile.workingHours[i].close = e.target.value))} />
                          </td>
                          <td className="px-4 py-2">
                            <Switch
                              aria-label={`${w.day}: dam olish kuni`}
                              disabled={readOnly}
                              checked={!w.open}
                              onCheckedChange={(v) =>
                                set((d) => {
                                  d.profile.workingHours[i].open = v ? null : '09:00';
                                  d.profile.workingHours[i].close = v ? null : '18:00';
                                })
                              }
                            />
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </Block>
            </>
          )}

          {active === 'photos' && (
            <Block stacked={stacked} title={`Suratlar (${draft.profile.photos.length}/10)`} description="Yulduzcha — asosiy rasm. Har bir rasm 3 MB gacha.">
              <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-4">
                {draft.profile.photos.map((p, i) => (
                  <figure key={p.id} className={cn('group relative overflow-hidden rounded-xl border bg-card shadow-[var(--shadow-xs)]', p.isMain && 'ring-2 ring-[var(--brand)]')}>
                    <StoredImg src={p.url} alt={p.caption} className="aspect-[4/3] w-full object-cover" />
                    <figcaption className="flex items-center gap-1.5 px-2.5 py-2">
                      <input disabled={readOnly} value={p.caption} onChange={(e) => set((d) => (d.profile.photos[i].caption = e.target.value))} className="min-w-0 flex-1 bg-transparent text-[13px] outline-none" />
                      {!readOnly && (
                        <>
                          <button type="button" title="Asosiy rasm" onClick={() => set((d) => d.profile.photos.forEach((x, j) => (x.isMain = j === i)))}>
                            <Star className={cn('size-4', p.isMain ? 'fill-[var(--series-3)] text-[var(--series-3)]' : 'text-muted-foreground')} />
                          </button>
                          <button type="button" title="O'chirish" onClick={() => set((d) => d.profile.photos.splice(i, 1))}>
                            <Trash2 className="size-4 text-muted-foreground hover:text-[var(--color-error)]" />
                          </button>
                        </>
                      )}
                    </figcaption>
                  </figure>
                ))}
                {!readOnly && draft.profile.photos.length < 10 && (
                  <UploadTile
                    onFile={(url, name) =>
                      set((d) => d.profile.photos.push({ id: `ph-${Date.now()}`, url, caption: name.replace(/\.[^.]+$/, ''), kind: 'interior', isMain: d.profile.photos.length === 0 }))
                    }
                  />
                )}
              </div>
              {readOnly && draft.profile.photos.length === 0 && <div className="rounded-xl border border-dashed p-6 text-center text-[13px] text-muted-foreground">Suratlar yo&apos;q</div>}
            </Block>
          )}

          {active === 'building' && (
            <Block stacked={stacked} title="Bino va jihozlar" description="Statistik hisobotlardagi moddiy-texnik baza ko'rsatkichlari bilan solishtiriladi.">
              <Grid>
                {(
                  [
                    ['areaM2', 'Maydon (m²)'],
                    ['readingRooms', "O'quv zallari"],
                    ['seats', "O'rindiqlar"],
                    ['computers', 'Kompyuterlar'],
                  ] as const
                ).map(([k, l]) => (
                  <Field key={k} label={l}>
                    <Input disabled={readOnly} type="number" min={0} value={draft.profile.building[k] ?? ''} onChange={(e) => set((d) => (d.profile.building[k] = e.target.value ? Number(e.target.value) : undefined))} />
                  </Field>
                ))}
              </Grid>
              <label className="mt-4 flex cursor-pointer items-center justify-between gap-4 rounded-xl border px-4 py-3">
                <span className="min-w-0">
                  <span className="block text-[14px] font-medium">Wi-Fi</span>
                  <span className="block text-[13px] text-muted-foreground">Kitobxonlar uchun bepul simsiz internet mavjud</span>
                </span>
                <Switch aria-label="Wi-Fi mavjud" disabled={readOnly} checked={Boolean(draft.profile.building.wifi)} onCheckedChange={(v) => set((d) => (d.profile.building.wifi = v))} />
              </label>
            </Block>
          )}
          {buildingOpened && (
            <div hidden={active !== 'building'}>
              <BuildingData orgId={org.id} stacked={stacked} canEdit={(Boolean(bypassModeration) || Boolean(confirm)) && !readOnly} confirm={confirm} onSaved={onSaved} />
            </div>
          )}

          {active === 'social' && (
            <Block stacked={stacked} title="Ijtimoiy tarmoqlar" description="Jadval-5 (ijtimoiy tarmoqlardagi faollik) havolalari shu yerdan avtomatik to'ldiriladi.">
              <Grid>
                {(
                  [
                    ['website', 'Veb-sayt'],
                    ['facebook', 'Facebook'],
                    ['instagram', 'Instagram'],
                    ['telegramChannel', 'Telegram kanal'],
                    ['telegramGroup', 'Telegram guruh'],
                    ['youtube', 'YouTube'],
                    ['x', 'X (Twitter)'],
                    ['whatsapp', 'WhatsApp'],
                  ] as const
                ).map(([k, l]) => (
                  <Field key={k} label={l} error={errors[`social.${k}`]}>
                    <Input disabled={readOnly} placeholder="https://" value={draft.profile.social[k] ?? ''} onChange={(e) => set((d) => (d.profile.social[k] = e.target.value || undefined))} />
                  </Field>
                ))}
              </Grid>
            </Block>
          )}

          {active === 'points' && (
            <Block stacked={stacked} title="Ko'chma punktlar / filiallar" description="Ixtiyoriy — tashkilotda ko'chma punkt yoki filial bo'lsa qo'shing.">
              <div className="space-y-3">
                {draft.profile.mobilePoints.length === 0 && <div className="rounded-xl border border-dashed p-6 text-center text-[13px] text-muted-foreground">Punktlar qo&apos;shilmagan</div>}
                {draft.profile.mobilePoints.map((m, i) => (
                  <div key={m.id} className="grid gap-2.5 rounded-xl border bg-[var(--color-subtle)] p-3 md:grid-cols-[1fr_1fr_160px_auto]">
                    <Input disabled={readOnly} value={m.name} onChange={(e) => set((d) => (d.profile.mobilePoints[i].name = e.target.value))} placeholder="Nomi" aria-label="Nomi" />
                    <Input disabled={readOnly} value={m.address} onChange={(e) => set((d) => (d.profile.mobilePoints[i].address = e.target.value))} placeholder="Manzil" aria-label="Manzil" />
                    <Select disabled={readOnly} value={m.kind} onValueChange={(v) => set((d) => (d.profile.mobilePoints[i].kind = v as typeof m.kind))}>
                      <SelectTrigger className="w-full" aria-label="Turi">
                        <SelectValue />
                      </SelectTrigger>
                      <SelectContent>
                        <SelectItem value="ko'chma punkt">Ko&apos;chma punkt</SelectItem>
                        <SelectItem value="filial">Filial</SelectItem>
                      </SelectContent>
                    </Select>
                    {!readOnly && (
                      <Button variant="outline" size="icon" onClick={() => set((d) => d.profile.mobilePoints.splice(i, 1))} aria-label="O'chirish" className="text-muted-foreground hover:text-[var(--color-error)]">
                        <Trash2 />
                      </Button>
                    )}
                  </div>
                ))}
                {!readOnly && (
                  <Button variant="outline" onClick={() => set((d) => d.profile.mobilePoints.push({ id: `mp-${Date.now()}`, name: '', address: '', kind: "ko'chma punkt" }))}>
                    <Plus /> Punkt qo&apos;shish
                  </Button>
                )}
              </div>
            </Block>
          )}

          {active === 'history' && (
            <Block stacked={stacked} title="O'zgarishlar tarixi" description="Oxirgi 30 ta o'zgarish va moderatsiya qarorlari.">
              <ol className="space-y-0">
                {pending.map((m) => (
                  <HistoryItem key={m.id} at={m.requestedAt} by={who(m.requestedBy)} tone="mid">
                    Moderatsiyaga yuborildi: <b className="font-medium">{fieldLabel(m.field)}</b> — {short(m.from)} → {short(m.to)}{' '}
                    <span className="text-[var(--tone-amber-fg)]">· tasdiq kutilmoqda</span>
                  </HistoryItem>
                ))}
                {[...org.history]
                  .reverse()
                  .slice(0, 30)
                  .map((h) => (
                    <HistoryItem key={h.id} at={h.at} by={h.by} tone="primary">
                      <b className="font-medium">{fieldLabel(h.field)}</b>: {short(h.from)} → {short(h.to)} {h.note && <span className="text-muted-foreground">({h.note})</span>}
                    </HistoryItem>
                  ))}
                {moderation
                  .filter((m) => m.orgId === org.id && m.status !== 'pending')
                  .map((m) => (
                    <HistoryItem key={m.id} at={m.decidedAt} by={who(m.decidedBy)} tone={m.status === 'approved' ? 'good' : 'bad'}>
                      Moderatsiya: <b className="font-medium">{fieldLabel(m.field)}</b> —{' '}
                      <span className={m.status === 'approved' ? 'text-[var(--tone-green-fg)]' : 'text-[var(--tone-rose-fg)]'}>{m.status === 'approved' ? 'tasdiqlandi' : 'rad etildi'}</span>
                    </HistoryItem>
                  ))}
                {org.history.length === 0 && !moderation.some((m) => m.orgId === org.id) && (
                  <li className="flex flex-col items-center gap-2 rounded-xl border border-dashed px-6 py-8 text-center">
                    <span className="flex size-10 items-center justify-center rounded-full bg-secondary text-muted-foreground">
                      <History className="size-4" />
                    </span>
                    <span className="text-[14px] font-medium">O&apos;zgarishlar yo&apos;q</span>
                    <span className="text-[13px] text-muted-foreground">Profil saqlangach o&apos;zgarishlar va moderatsiya qarorlari shu yerda ko&apos;rinadi.</span>
                  </li>
                )}
              </ol>
            </Block>
          )}
        </div>
      </div>

      {/* mobil: saqlanmagan o'zgarishlar paneli */}
      {!readOnly && changed.length > 0 && (
        <div className="fade-in-up fixed inset-x-3 bottom-3 z-40 flex flex-wrap items-center gap-x-3 gap-y-2 rounded-2xl border bg-card px-4 py-3 shadow-[var(--shadow-pop)] md:hidden">
          <span className="flex min-w-0 flex-1 items-center gap-2 text-[13px]">
            <span className="size-2 shrink-0 animate-pulse rounded-full bg-[var(--series-3)]" />
            <span className="min-w-0">
              <span className="font-medium">{changed.length} ta saqlanmagan o&apos;zgarish</span>
              {changed.some((c) => MODERATED.has(c)) && !bypassModeration && <span className="block text-[12px] text-[var(--tone-amber-fg)]">Muhim maydonlar tasdiqqa yuboriladi</span>}
            </span>
          </span>
          <div className="flex items-center gap-2">
            <Button variant="outline" size="sm" onClick={reset}>
              Bekor qilish
            </Button>
            <Button size="sm" onClick={save} disabled={busy}>
              {busy ? <Loader2 className="animate-spin" /> : <Save />} Saqlash
            </Button>
          </div>
        </div>
      )}
    </div>
  );
}

function short(v: unknown): string {
  if (v === null || v === undefined || v === '') return '—';
  const s = typeof v === 'object' ? JSON.stringify(v) : String(v);
  return s.length > 60 ? `${s.slice(0, 57)}…` : s;
}

function fieldLabel(f: string): string {
  const map: Record<string, string> = {
    name: 'Nomi',
    shortName: 'Qisqa nomi',
    type: 'Turi',
    parentId: 'Yuqori tashkilot',
    regionId: 'Hudud',
    status: 'Holat',
    created: 'Yaratildi',
    'profile.stir': 'STIR',
    'profile.fullName': "To'liq nomi",
    'profile.director': 'Rahbar',
    'profile.address': 'Manzil',
    'profile.location': 'Lokatsiya',
    'profile.contacts': 'Aloqa',
    'profile.workingHours': 'Ish vaqti',
    'profile.photos': 'Suratlar',
    'profile.building': 'Bino',
    'profile.social': 'Ijtimoiy tarmoqlar',
    'profile.mobilePoints': "Ko'chma punktlar",
    'profile.foundedYear': 'Tashkil etilgan yili',
  };
  return map[f] ?? f;
}

/** Trendora Settings bo'limi: chapda sarlavha va izoh, o'ngda maydonlar */
function Block({ title, description, children, stacked }: { title: string; description?: string; children: ReactNode; stacked?: boolean }) {
  return (
    <section className={cn('grid min-w-0 gap-4 border-b px-4 py-5 last:border-b-0 sm:px-6 sm:py-6', !stacked && 'xl:grid-cols-[minmax(0,220px)_minmax(0,1fr)] xl:gap-8')}>
      <div className="min-w-0">
        <h3 className="text-[16px] leading-6 font-semibold tracking-[-0.01em]">{title}</h3>
        {description && <p className="mt-1 text-[13.5px] leading-snug text-muted-foreground">{description}</p>}
      </div>
      <div className="min-w-0">{children}</div>
    </section>
  );
}

function Grid({ children, className }: { children: ReactNode; className?: string }) {
  return <div className={cn('grid gap-4 md:grid-cols-2', className)}>{children}</div>;
}

/** Moderatsiya belgisi */
function ModeratedPill() {
  return (
    <span className="inline-flex h-[18px] items-center gap-0.5 rounded-full bg-[var(--tone-violet-bg)] px-1.5 align-middle text-[10.5px] font-medium text-[var(--tone-violet-fg)]">
      <ShieldCheck className="size-3" /> moderatsiya
    </span>
  );
}

function Field({ label, children, moderated, pending, error, hint, className }: { label: string; children: ReactNode; moderated?: boolean; pending?: boolean; error?: string; hint?: string; className?: string }) {
  const id = useId();
  const noteId = `${id}-note`;
  // yagona maydon elementiga id (label htmlFor) va izoh/xato havolasi ulanadi; Select kabi murakkab bolalar — o'z aria-label'i bilan
  const control =
    isValidElement(children) && children.type === Input
      ? cloneElement(children as ReactElement<Record<string, unknown>>, {
          id,
          'aria-invalid': error ? true : undefined,
          'aria-describedby': error || hint ? noteId : undefined,
        })
      : children;
  return (
    <div className={cn('min-w-0 space-y-1.5', className)}>
      <Label htmlFor={control !== children ? id : undefined} className="flex flex-wrap items-center gap-1.5 text-[13px] font-medium text-foreground">
        {label}
        {moderated && (
          <span title="O'zgarishi boshqaruvchi tasdig'idan o'tadi">
            <ModeratedPill />
          </span>
        )}
        {pending && (
          <span className="inline-flex h-[18px] items-center gap-0.5 rounded-full bg-[var(--tone-amber-bg)] px-1.5 text-[10.5px] font-medium text-[var(--tone-amber-fg)]">
            <Clock className="size-3" /> tasdiqlash kutilmoqda
          </span>
        )}
      </Label>
      {control}
      {error ? (
        <div id={noteId} className="flex items-center gap-1 text-[12px] text-[var(--color-error)]">
          <Info className="size-3.5" /> {error}
        </div>
      ) : (
        hint && (
          <div id={noteId} className="text-[12px] text-[var(--color-text-faint)]">
            {hint}
          </div>
        )
      )}
    </div>
  );
}

/** Tarix yozuvi (vaqt chizig'i) */
function HistoryItem({ at, by, tone, children }: { at?: string; by?: string; tone: 'primary' | 'good' | 'bad' | 'mid'; children: ReactNode }) {
  return (
    <li className="relative flex gap-3 pb-4 last:pb-0">
      <span className="absolute top-4 bottom-0 left-[5px] w-px bg-border" aria-hidden />
      <span className={cn('relative mt-1.5 size-[11px] shrink-0 rounded-full border-2 border-card ring-1', tone === 'good' ? 'bg-[var(--series-4)] ring-[var(--series-4)]' : tone === 'bad' ? 'bg-[var(--color-error)] ring-[var(--color-error)]' : tone === 'mid' ? 'bg-[var(--series-3)] ring-[var(--series-3)]' : 'bg-[var(--brand)] ring-[var(--brand)]')} />
      <div className="min-w-0 flex-1 text-[13.5px]">
        <div className="min-w-0 break-words">{children}</div>
        <div className="mt-0.5 flex flex-wrap items-center gap-x-1.5 text-[12px] text-[var(--color-text-faint)]">
          <span className="tabular">{fmtDateTime(at)}</span>
          {by && <span>· {by}</span>}
        </div>
      </div>
    </li>
  );
}

/**
 * Rasm brauzer omboriga (IndexedDB) yoziladi: 1600 px gacha kichraytirilib, JPEG. Profilda faqat havola (`idb:…`)
 * saqlanadi — data URL localStorage kvotasini (5 MB) to'ldirib yuborardi. Xato bo'lsa — o'zbekcha xabar, null.
 */
async function storePhoto(f: File): Promise<string | null> {
  try {
    return await storeImage(f, f.name);
  } catch (err) {
    toast.error(err instanceof FileStoreError ? err.message : "Rasmni saqlab bo'lmadi");
    return null;
  }
}

function PhotoPicker({ url, onChange, readOnly }: { url?: string; onChange: (url: string | undefined) => void; readOnly?: boolean }) {
  const input = useRef<HTMLInputElement>(null);
  return (
    <div className="flex flex-col items-center gap-2">
      <div className="size-28 overflow-hidden rounded-full border bg-[var(--color-subtle)] shadow-[var(--shadow-xs)]">
        {url ? <StoredImg src={url} alt="Rahbar surati" className="size-full object-cover" /> : <div className="flex size-full items-center justify-center text-muted-foreground"><UserRound className="size-8 opacity-60" /></div>}
      </div>
      {!readOnly && (
        <>
          <input
            ref={input}
            type="file"
            accept="image/*"
            className="hidden"
            onChange={async (e) => {
              const f = e.target.files?.[0];
              e.target.value = '';
              const ref = f ? await storePhoto(f) : null;
              if (ref) onChange(ref);
            }}
          />
          <Button variant="outline" size="sm" onClick={() => input.current?.click()}>
            <Upload /> Surat yuklash
          </Button>
        </>
      )}
    </div>
  );
}

function UploadTile({ onFile }: { onFile: (url: string, name: string) => void }) {
  const input = useRef<HTMLInputElement>(null);
  return (
    <>
      <input
        ref={input}
        type="file"
        accept="image/*"
        className="hidden"
        onChange={async (e) => {
          const f = e.target.files?.[0];
          if (!f) return;
          if (f.size > 3 * 1024 * 1024) {
            toast.error('Rasm hajmi 3 MB dan oshmasin');
            return;
          }
          e.target.value = '';
          const ref = await storePhoto(f);
          if (ref) onFile(ref, f.name);
        }}
      />
      <button
        type="button"
        onClick={() => input.current?.click()}
        className="flex min-h-32 flex-col items-center justify-center gap-2 rounded-xl border-2 border-dashed border-input bg-[var(--color-subtle)] p-3 text-[13px] text-muted-foreground transition-colors hover:border-[var(--color-primary-ghost)] hover:text-foreground"
      >
        <span className="flex size-9 items-center justify-center rounded-full border bg-card shadow-[var(--shadow-xs)]">
          <ImagePlus className="size-4" />
        </span>
        <span>
          Rasm <span className="font-semibold text-[var(--color-primary-hex)]">qo&apos;shish</span>
        </span>
      </button>
    </>
  );
}
