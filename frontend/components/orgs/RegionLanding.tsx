'use client';

// Bo'limning birinchi sahifasi: faqat viloyatlar. Qidiruv esa barcha AKMlar bo'yicha (nom, sigla, tuman, manzil).

import { useDeferredValue, useMemo, useState, type ReactNode } from 'react';
import Link from 'next/link';
import { ChevronRight, LayoutGrid, Map as MapIcon, MapPin, Search, X } from 'lucide-react';
import { cn } from '@/lib/utils';
import { Input } from '@/components/ui/input';
import { EmptyState, ErrorState, PageSkeleton } from '@/components/common/states';
import { OrgAvatar } from '@/components/common/visual';
import { OrgMap } from '@/components/map/OrgMap';
import { RegionShape } from '@/components/map/RegionShape';
import { useRegionCards } from '@/components/passport/usePassport';
import { fmtValue, searchKey, searchOrgs } from '@/lib/passport';
import type { RegionCard } from '@/services/passports';
import { Sigla } from './parts';

const LIMIT = 60;
const focusRing = 'focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:outline-none';

export function RegionLanding({ actions, regionHref, orgHref, onOpen }: { actions?: ReactNode; regionHref: (id: string) => string; orgHref: (id: string) => string; onOpen: (href: string) => void }) {
  const { data, error, reload } = useRegionCards();
  const [q, setQ] = useState('');
  const [view, setView] = useState<'cards' | 'map'>('cards');
  const query = useDeferredValue(q);
  const names = useMemo(() => new Map((data?.regions ?? []).map((r) => [r.id, r.name])), [data]);
  const found = useMemo(() => searchOrgs(data?.organizations ?? [], names, query), [data, names, query]);
  const searching = searchKey(query) !== '';
  const regions = useMemo(() => {
    const needle = searchKey(query);
    return (data?.regions ?? []).filter((r) => !needle || searchKey(r.name).includes(needle));
  }, [data, query]);

  if (!data) return error ? <ErrorState description={error} onRetry={reload} /> : <PageSkeleton />;

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 xl:flex-row xl:items-end">
        <div className="min-w-0 flex-1">
          <h1 className="text-[26px] leading-tight font-semibold tracking-[-0.02em]">Tashkilotlar</h1>
          <p className="mt-1 text-[15px] text-muted-foreground">
            {data.regions.length} hudud · {data.organizations.length} AKM
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2.5 xl:w-[760px]">
          <div className="relative min-w-0 flex-1 basis-72">
            <Search className="pointer-events-none absolute top-1/2 left-4 size-5 -translate-y-1/2 text-muted-foreground" />
            <Input
              value={q}
              onChange={(e) => setQ(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Escape') setQ('');
                if (e.key === 'Enter' && found.length === 1) onOpen(orgHref(found[0].id));
              }}
              placeholder="Barcha AKMlar bo'yicha qidirish: nomi, siglasi, tumani…"
              aria-label="Barcha AKMlar bo'yicha qidirish"
              className="h-12 pr-11 pl-12 text-[16px]"
            />
            {q && (
              <button type="button" onClick={() => setQ('')} aria-label="Tozalash" className={cn('absolute top-1/2 right-2.5 flex size-8 -translate-y-1/2 items-center justify-center rounded-lg text-muted-foreground hover:bg-secondary', focusRing)}>
                <X className="size-4" />
              </button>
            )}
          </div>
          <div className="inline-flex h-12 items-center rounded-[12px] border bg-secondary p-1" role="group" aria-label="Ko'rinish">
            {(
              [
                ['cards', 'Viloyatlar', LayoutGrid],
                ['map', 'Xarita', MapIcon],
              ] as const
            ).map(([v, label, Icon]) => (
              <button
                key={v}
                type="button"
                aria-pressed={view === v}
                onClick={() => setView(v)}
                className={cn('inline-flex h-full items-center gap-2 rounded-[9px] px-3.5 text-[14px] font-medium transition', focusRing, view === v ? 'bg-card text-foreground shadow-[var(--shadow-xs)]' : 'text-muted-foreground hover:text-foreground')}
              >
                <Icon className="size-4" /> {label}
              </button>
            ))}
          </div>
          {actions}
        </div>
      </div>

      {searching && !regions.length && !found.length && <EmptyState icon={<Search />} title="Hech narsa topilmadi" description="Nomi, siglasi yoki tumanini boshqacha yozib ko'ring." />}

      {view === 'map' ? (
        <OrgMap orgs={searching ? found : data.organizations} labels={false} hrefOf={(o) => orgHref(o.id)} onOpen={onOpen} className="h-[calc(100dvh-230px)] min-h-[460px] rounded-2xl border" />
      ) : (
        <>
          {regions.length > 0 && (
            <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 min-[100rem]:grid-cols-5">
              {regions.map((r) => (
                <li key={r.id}>
                  <RegionTile region={r} href={regionHref(r.id)} />
                </li>
              ))}
            </ul>
          )}
          {found.length > 0 && (
            <section className="space-y-3">
              <h2 className="text-[16px] font-semibold">
                AKMlar <span className="font-normal text-muted-foreground">· {found.length} ta</span>
              </h2>
              <ul className="grid gap-3 md:grid-cols-2 min-[100rem]:grid-cols-3">
                {found.slice(0, LIMIT).map((o) => (
                  <li key={o.id}>
                    <Link href={orgHref(o.id)} className={cn('flex items-center gap-3.5 rounded-2xl border bg-card p-4 shadow-[var(--shadow-card)] transition hover:border-[var(--color-primary-ghost)] hover:bg-[var(--color-primary-soft)]', focusRing)}>
                      <OrgAvatar name={o.shortName} />
                      <span className="min-w-0 flex-1">
                        <span className="block truncate text-[16px] font-semibold">{o.shortName}</span>
                        <span className="block truncate text-[13.5px] text-muted-foreground">{[names.get(o.regionId), o.address].filter(Boolean).join(' · ')}</span>
                      </span>
                      {o.sigla && <Sigla>{o.sigla}</Sigla>}
                    </Link>
                  </li>
                ))}
              </ul>
              {found.length > LIMIT && <p className="text-[13.5px] text-muted-foreground">Birinchi {LIMIT} tasi ko&apos;rsatildi — qidiruvni aniqlashtiring.</p>}
            </section>
          )}
        </>
      )}
    </div>
  );
}

function RegionTile({ region, href }: { region: RegionCard; href: string }) {
  return (
    <Link href={href} className={cn('group flex h-full items-center gap-4 rounded-2xl border bg-card p-5 shadow-[var(--shadow-card)] transition hover:-translate-y-0.5 hover:border-[var(--color-primary-ghost)] hover:shadow-[var(--shadow-pop)]', focusRing)}>
      <RegionShape code={region.code} className="size-[76px] text-[var(--color-primary-hex)]" />
      <span className="min-w-0 flex-1">
        <span className="block text-[18px] leading-snug font-semibold tracking-[-0.01em]">{region.name}</span>
        <span className="mt-1.5 flex items-center gap-1.5 text-[14px] text-muted-foreground">
          <MapPin className="size-4 shrink-0" /> {region.orgCount} AKM
        </span>
        {region.summary.population !== null && <span className="mt-0.5 block text-[14px] text-muted-foreground tabular">{fmtValue(region.summary.population)} aholi</span>}
      </span>
      <ChevronRight className="size-5 shrink-0 text-[var(--color-text-faint)] transition group-hover:translate-x-0.5 group-hover:text-[var(--color-primary-hex)]" />
    </Link>
  );
}
