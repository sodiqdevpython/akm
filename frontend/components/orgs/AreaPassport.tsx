'use client';

// Hudud pasporti: viloyat yoki tuman (shahar). Tepada pasport to'liq kenglikda, ostida — xarita va ichkariga o'tish ro'yxati.

import { useMemo, useState } from 'react';
import Link from 'next/link';
import { ChevronRight, MapPin, MapPinOff, Pencil } from 'lucide-react';
import { cn } from '@/lib/utils';
import { Button } from '@/components/ui/button';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { ErrorState, PageSkeleton } from '@/components/common/states';
import { OrgMap } from '@/components/map/OrgMap';
import { PassportSheet } from '@/components/passport/PassportSheet';
import { usePassport, usePassportEditor } from '@/components/passport/usePassport';
import type { PassportOrg } from '@/services/passports';
import { Crumbs, FullscreenButton, Sigla } from './parts';

export interface OrgLinks {
  /** «Tashkilotlar» bosh sahifasi; viloyat AKMda yo'q — uning boshi o'z hududi */
  home?: string;
  region: (id: string) => string;
  district: (id: string) => string;
  org: (id: string) => string;
}

const rowClass = 'group flex min-h-[68px] items-center gap-3 px-5 py-3 transition hover:bg-[var(--color-primary-soft)]';
const linkClass = 'min-w-0 flex-1 rounded-md after:absolute after:inset-0 focus-visible:outline-none focus-visible:after:ring-3 focus-visible:after:ring-ring/50 focus-visible:after:ring-inset';

export function AreaPassport({ kind, id, canEdit, links, onOpen }: { kind: 'region' | 'district'; id: string; canEdit: boolean; links: OrgLinks; onOpen: (href: string) => void }) {
  const { data: passport, error, reload, replace } = usePassport(kind, id);
  const editor = usePassportEditor(passport, canEdit && Boolean(passport?.blocks.length), replace, reload);
  const [focus, setFocus] = useState<{ id: string; at: number } | null>(null);
  const byId = useMemo(() => new Map((passport?.organizations ?? []).map((o) => [o.id, o])), [passport]);

  if (!passport) return error ? <ErrorState description={error} onRetry={reload} /> : <PageSkeleton />;

  const regional = passport.organizations.filter((o) => o.level === 'region');
  const located = passport.organizations.filter((o) => o.location).length;
  const showOnMap = (o: PassportOrg) => {
    setFocus((f) => ({ id: o.id, at: (f?.at ?? 0) + 1 }));
    document.getElementById('area-map')?.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
  };
  const pinButton = (orgs: PassportOrg[]) => {
    const target = orgs.find((o) => o.location);
    return target ? (
      <button type="button" onClick={() => showOnMap(target)} aria-label={`${target.shortName} — xaritada ko'rsatish`} title="Xaritada ko'rsatish" className="relative z-10 flex size-9 shrink-0 items-center justify-center rounded-lg text-[var(--color-primary-hex)] transition hover:bg-card focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:outline-none">
        <MapPin className="size-[18px]" />
      </button>
    ) : (
      <span title="Xaritadagi joyi kiritilmagan" className="flex size-9 shrink-0 items-center justify-center text-[var(--color-text-faint)]">
        <MapPinOff className="size-[18px]" aria-label="xaritadagi joyi kiritilmagan" />
      </span>
    );
  };
  const orgRow = (o: PassportOrg) => (
    <li key={o.id} className={cn(rowClass, 'relative')}>
      <Link href={links.org(o.id)} className={linkClass}>
        <span className="block truncate text-[16px] font-semibold">{o.shortName}</span>
        <span className="block truncate text-[13.5px] text-muted-foreground">{o.address || o.type}</span>
      </Link>
      {o.sigla && <Sigla>{o.sigla}</Sigla>}
      {pinButton([o])}
      <ChevronRight className="size-5 shrink-0 text-[var(--color-text-faint)]" />
    </li>
  );

  return (
    <div className="space-y-6">
      <header className="flex flex-col gap-4 xl:flex-row xl:items-end">
        <div className="min-w-0 flex-1 space-y-2">
          <Crumbs items={[...(links.home ? [{ label: 'Tashkilotlar', href: links.home }] : []), ...(kind === 'district' ? [{ label: passport.region.name, href: links.region(passport.region.id) }] : []), { label: passport.name }]} />
          <h1 className="text-[28px] leading-tight font-semibold tracking-[-0.02em] md:text-[32px]">
            {passport.name} <span className="font-medium text-muted-foreground">· hudud pasporti</span>
          </h1>
        </div>
        <div className="flex flex-wrap items-center gap-2.5">
          {passport.districts.length > 0 && (
            <Select value="" onValueChange={(v) => editor.confirmLeave(() => onOpen(links.district(v)))}>
              <SelectTrigger className="w-56" aria-label="Tumanga o'tish">
                <MapPin className="text-muted-foreground" />
                <SelectValue placeholder="Tuman yoki shahar" />
              </SelectTrigger>
              <SelectContent>
                {passport.districts.map((d) => (
                  <SelectItem key={d.id} value={d.id}>
                    {d.name}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          )}
          <FullscreenButton />
          {editor.canEdit && !editor.editing && (
            <Button onClick={() => editor.start()}>
              <Pencil /> Tahrirlash
            </Button>
          )}
        </div>
      </header>

      <PassportSheet passport={passport} editor={editor} />

      <section className="grid gap-5 lg:grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)]" aria-label="Xarita va AKMlar">
        <div className="min-w-0 overflow-hidden rounded-2xl border bg-card shadow-[var(--shadow-card)]">
          <div className="flex items-center justify-between gap-3 border-b px-5 py-4">
            <h2 className="text-[18px] font-semibold tracking-[-0.01em]">Xarita</h2>
            <span className="text-[14px] text-muted-foreground">
              {located} / {passport.organizations.length} AKM joyi ma&apos;lum
            </span>
          </div>
          <div id="area-map">
            <OrgMap orgs={passport.organizations} regionCode={kind === 'region' ? passport.region.code : undefined} hrefOf={(o) => links.org(o.id)} onOpen={(href) => editor.confirmLeave(() => onOpen(href))} focus={focus} className="h-[420px] lg:h-[640px]" />
          </div>
        </div>
        <div className="flex min-w-0 flex-col overflow-hidden rounded-2xl border bg-card shadow-[var(--shadow-card)]">
          <div className="flex items-center justify-between gap-3 border-b px-5 py-4">
            <h2 className="text-[18px] font-semibold tracking-[-0.01em]">{kind === 'region' ? 'Tuman va shaharlar' : 'AKMlar'}</h2>
            <span className="text-[14px] text-muted-foreground tabular">{kind === 'region' ? passport.districts.length : passport.organizations.length}</span>
          </div>
          <ul className="min-h-0 flex-1 divide-y overflow-y-auto lg:h-[640px] lg:flex-none">
            {kind === 'district' ? passport.organizations.map(orgRow) : regional.map(orgRow)}
            {passport.districts.map((d) => {
              const orgs = d.orgIds.map((x) => byId.get(x)).filter((o): o is PassportOrg => Boolean(o));
              return (
                <li key={d.id} className={cn(rowClass, 'relative')}>
                  <Link href={links.district(d.id)} className={linkClass}>
                    <span className="block truncate text-[16px] font-semibold">{d.name}</span>
                    <span className="block truncate text-[13.5px] text-muted-foreground">{orgs.length > 1 ? `${orgs.length} AKM: ${orgs.map((o) => o.shortName).join(', ')}` : orgs[0]?.shortName}</span>
                  </Link>
                  {pinButton(orgs)}
                  <ChevronRight className="size-5 shrink-0 text-[var(--color-text-faint)]" />
                </li>
              );
            })}
          </ul>
        </div>
      </section>
      {editor.dialog}
    </div>
  );
}
