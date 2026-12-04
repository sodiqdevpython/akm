'use client';

// B11 / Reyting (Trendora): AKMlar va hududlar — shohsupa (top-3), ball, sifat indeksi, o'z vaqtida %, trend pill'i.

import { PageTitle } from '@/components/common/PageHeader';
import { useMemo, useState } from 'react';
import { useRouter } from 'next/navigation';
import { Award, Crown, Info, Medal, Trophy } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { FilterTabs } from '@/components/common/FilterTabs';
import { Popover, PopoverContent, PopoverTrigger } from '@/components/ui/popover';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { DataTable, type Column } from '@/components/common/DataTable';
import { ScoreBadge } from '@/components/common/badges';
import { EmptyState } from '@/components/common/states';
import { Bar, OrgAvatar } from '@/components/common/visual';
import { DeltaPill, RankBadge } from '@/components/leader/DeltaPill';
import { useCampaigns, useDeferred, useOrgs, useRegions, useSource } from '@/services/hooks';
import { ProvisionalBadge } from '@/components/leader/DataStatus';
import { useDataFilter } from '@/services/dataFilter';
import { isCampaignFinal, nowOf, periodState, previousCampaign, rankRows, ratingRows, regionRating, type RatingRow, type Src } from '@/services/analytics';
import { fmtNum } from '@/lib/format';
import { cn } from '@/lib/utils';

function Trend({ v }: { v: number | null }) {
  return <DeltaPill value={v} suffix="" signed />;
}

function RankCell({ rank, tied }: { rank: number; tied: boolean }) {
  return <RankBadge rank={rank} tied={tied} />;
}

interface PodiumItem {
  key: string;
  rank: number;
  tied: boolean;
  name: string;
  sub?: string;
  qi: number | null;
  score: number | null;
  onTime: number | null;
  trend: number | null;
  onClick?: () => void;
}

const PODIUM_PILL = [
  'brand-grad shadow-[0_1px_2px_rgb(37_99_235/0.25)]',
  'bg-[#eef1f5] text-[#4a5163] ring-1 ring-[#d5dae2] dark:bg-[#22252e] dark:text-[#c5ccd8] dark:ring-[#3a3f4b]',
  'bg-[#fbeee4] text-[#8a4a1c] ring-1 ring-[#efc6a6] dark:bg-[#3a2416] dark:text-[#f0b48a] dark:ring-[#6b4128]',
];

/**
 * Shohsupa (Trendora): oq kartalar, 1-o'rin — ko'k urg'u; tartib 2 — 1 — 3 (mobil: 1, 2, 3).
 * Teng o'rinlar umumiy: "=1-o'rin" — bir xil medal uslubi.
 */
function Podium({ items }: { items: PodiumItem[] }) {
  if (items.length < 3) return null;
  const order = [1, 0, 2];
  return (
    <div className="grid gap-4 md:grid-cols-3 md:items-end">
      {order.map((idx) => {
        const it = items[idx];
        const rank = it.rank;
        const style = Math.min(3, rank) - 1;
        const first = rank === 1;
        const Icon = first ? Crown : rank === 2 ? Medal : Award;
        const body = (
          <>
            {first && <span className="absolute inset-x-0 top-0 h-1 bg-[image:var(--brand-grad)]" />}
            <div className="flex items-center justify-between gap-2">
              <span className={cn('inline-flex h-[24px] items-center gap-1 rounded-full px-2.5 text-[12px] font-semibold', PODIUM_PILL[style])} title={it.tied ? "Teng natija — o'rin umumiy" : undefined}>
                <Icon className="size-3.5" />
                {it.tied ? '=' : ''}
                {rank}-o&apos;rin
              </span>
              <Trend v={it.trend} />
            </div>
            <div className="mt-4 flex flex-col items-center text-center">
              <span className={cn('rounded-full p-1', first ? 'bg-[var(--color-primary-soft)] ring-1 ring-[var(--color-primary-ghost)]' : 'bg-secondary')}>
                <OrgAvatar name={it.name} size="lg" className={first ? 'size-16 text-lg' : 'size-12'} />
              </span>
              <div className={cn('mt-3 w-full truncate font-semibold tracking-[-0.01em]', first ? 'text-[17px]' : 'text-[15px]')}>{it.name}</div>
              {it.sub && <div className="w-full truncate text-[12.5px] text-muted-foreground">{it.sub}</div>}
            </div>
            <div className="mt-4 grid grid-cols-3 divide-x rounded-xl border bg-[var(--color-subtle)] py-2.5 text-center">
              <div className="min-w-0 px-1">
                <div className="mono-label truncate">Indeks</div>
                <div className={cn('mt-0.5 font-semibold tracking-[-0.02em] tabular', first ? 'text-[20px] text-[var(--color-primary-hex)]' : 'text-[18px]')}>{fmtNum(it.qi, 1)}</div>
              </div>
              <div className="min-w-0 px-1">
                <div className="mono-label truncate">Ball</div>
                <div className="mt-1">
                  <ScoreBadge score={it.score === null ? null : Math.round(it.score * 10) / 10} />
                </div>
              </div>
              <div className="min-w-0 px-1">
                <div className="mono-label truncate">Vaqtida</div>
                <div className="mt-0.5 text-[18px] font-semibold tracking-[-0.02em] tabular">{it.onTime === null ? '—' : `${fmtNum(it.onTime, 0)}%`}</div>
              </div>
            </div>
            <Bar value={(it.qi ?? 0) / 100} tone={first ? 'primary' : 'auto'} className="mt-3" />
          </>
        );
        const cls = cn(
          'fade-in-up relative min-w-0 overflow-hidden rounded-2xl border bg-card p-5 text-left shadow-[var(--shadow-card)]',
          idx === 0 ? 'order-first md:order-none md:pb-8' : idx === 1 ? 'order-2 md:order-none' : 'order-3 md:order-none',
          first && 'border-[var(--color-primary-ghost)] md:shadow-[var(--shadow-card-hover)]',
          it.onClick && 'card-interactive cursor-pointer',
        );
        return it.onClick ? (
          <button key={it.key} type="button" onClick={it.onClick} className={cls}>
            {body}
          </button>
        ) : (
          <div key={it.key} className={cls}>
            {body}
          </div>
        );
      })}
    </div>
  );
}

export function RatingView({ base }: { base: 'manager' | 'leader' }) {
  const router = useRouter();
  const src = useSource() as unknown as Src;
  const orgs = useOrgs();
  const regions = useRegions();
  const campaigns = useCampaigns();
  const usable = campaigns.filter((c) => c.status !== 'draft');
  const [campaignId, setCampaignId] = useState<string | null>(null);
  const now = nowOf(src);
  // standart — eng so'nggi yakunlangan e'lon (ochiq e'lon reytingi dastlabki)
  const campaign = usable.find((c) => c.id === campaignId) ?? usable.find((c) => isCampaignFinal(c, now)) ?? usable[0];
  const final = campaign ? isCampaignFinal(campaign, now) : true;
  const prevCampaign = campaign && final ? previousCampaign(src, campaign) : undefined;
  const [acceptedOnly] = useDataFilter();
  const [tab, setTab] = useState<'orgs' | 'regions'>('orgs');
  const [level, setLevel] = useState<'all' | 'region' | 'district'>('all');
  const monitored = useMemo(() => orgs.filter((o) => o.level !== 'national' && o.status === 'active'), [orgs]);
  const data = useDeferred(() => (campaign ? ratingRows(src, campaign, monitored) : []), [src, campaign?.id, monitored]);

  // raqobat usulidagi o'rin: ko'rsatilgan yaxlitlashda teng — umumiy o'rin; tie-breaker: ball, o'z vaqtida %, erta yuborish
  const rows = useMemo(() => rankRows((data.value ?? []).filter((r) => level === 'all' || r.org.level === level).filter((r) => r.score !== null)), [data.value, level]);
  const regRows = useMemo(() => rankRows(regionRating(data.value ?? [], regions).filter((r) => r.qi !== null)), [data.value, regions]);

  if (!campaign) return <EmptyState title="Reyting uchun hisobot yuborish yo'q" description="Yuborilgan hisobotlar paydo bo'lgach reyting shu yerda ko'rinadi." />;

  const regionName = (id: string) => regions.find((x) => x.id === id)?.shortName ?? '';
  const orgHref = (orgId: string) => (base === 'leader' ? `/leader/orgs/${orgId}` : `/manager/organizations?org=${orgId}`);
  const openOrg = (orgId: string) => router.push(orgHref(orgId));

  const orgCols: Column<RatingRow & { rank: number; tied: boolean }>[] = [
    { key: 'rank', header: '#', cell: (r) => <RankCell rank={r.rank} tied={r.tied} />, sort: (r) => r.rank, exportValue: (r) => `${r.tied ? '=' : ''}${r.rank}` },
    {
      key: 'org',
      header: 'Tashkilot',
      cell: (r) => (
        <span className="flex min-w-0 items-center gap-2.5">
          <OrgAvatar name={r.org.shortName} />
          <span className="min-w-0">
            <span className="block truncate font-medium">{r.org.shortName}</span>
            <span className="block truncate text-[12px] text-muted-foreground">
              <span className="md:hidden">{regionName(r.org.regionId)} · </span>
              {r.org.type}
            </span>
          </span>
        </span>
      ),
      sort: (r) => r.org.shortName,
      exportValue: (r) => r.org.name,
    },
    { key: 'region', header: 'Hudud', cell: (r) => <span className="text-muted-foreground">{regionName(r.org.regionId)}</span>, sort: (r) => r.org.regionId, exportValue: (r) => regionName(r.org.regionId), hideBelow: 'md' },
    { key: 'score', header: 'Ball', align: 'right', cell: (r) => <ScoreBadge score={r.score} />, sort: (r) => r.score, exportValue: (r) => r.score ?? '' },
    {
      key: 'qi',
      header: 'Sifat indeksi',
      align: 'right',
      cell: (r) => (
        <span className="inline-flex items-center justify-end gap-2">
          <Bar value={(r.qi ?? 0) / 100} tone="auto" className="hidden w-16 lg:block" />
          <span className="w-9 text-right font-semibold tabular">{fmtNum(r.qi, 1)}</span>
        </span>
      ),
      sort: (r) => r.qi,
      exportValue: (r) => (r.qi === null ? '' : Math.round(r.qi * 10) / 10),
    },
    { key: 'ontime', header: "O'z vaqtida", align: 'right', cell: (r) => <span className="text-muted-foreground">{fmtNum(r.onTimePct, 0)}%</span>, sort: (r) => r.onTimePct, exportValue: (r) => Math.round(r.onTimePct), hideBelow: 'sm' },
    { key: 'trend', header: 'Trend', align: 'right', cell: (r) => <Trend v={r.trend} />, sort: (r) => r.trend, exportValue: (r) => (r.trend === null ? '' : Math.round(r.trend * 10) / 10) },
  ];
  type RR = (typeof regRows)[number];
  const regCols: Column<RR>[] = [
    { key: 'rank', header: '#', cell: (r) => <RankCell rank={r.rank} tied={r.tied} />, sort: (r) => r.rank, exportValue: (r) => `${r.tied ? '=' : ''}${r.rank}` },
    {
      key: 'region',
      header: 'Hudud',
      cell: (r) => (
        <span className="flex min-w-0 items-center gap-2.5">
          <OrgAvatar name={r.region.name} />
          <span className="min-w-0">
            <span className="block truncate font-medium">{r.region.name}</span>
            <span className="block truncate text-[12px] text-muted-foreground sm:hidden">{r.orgs} ta AKM</span>
          </span>
        </span>
      ),
      sort: (r) => r.region.name,
      exportValue: (r) => r.region.name,
    },
    { key: 'orgs', header: 'AKMlar', align: 'right', cell: (r) => r.orgs, exportValue: (r) => r.orgs, hideBelow: 'sm' },
    { key: 'score', header: "O'rtacha ball", align: 'right', cell: (r) => <ScoreBadge score={r.score === null ? null : Math.round(r.score * 10) / 10} />, sort: (r) => r.score, exportValue: (r) => (r.score === null ? '' : Math.round(r.score * 10) / 10) },
    {
      key: 'qi',
      header: 'Sifat indeksi',
      align: 'right',
      cell: (r) => (
        <span className="inline-flex items-center justify-end gap-2">
          <Bar value={(r.qi ?? 0) / 100} tone="auto" className="hidden w-16 lg:block" />
          <span className="w-9 text-right font-semibold tabular">{fmtNum(r.qi, 1)}</span>
        </span>
      ),
      sort: (r) => r.qi,
      exportValue: (r) => (r.qi === null ? '' : Math.round(r.qi * 10) / 10),
    },
    { key: 'ontime', header: "O'z vaqtida", align: 'right', cell: (r) => <span className="text-muted-foreground">{fmtNum(r.onTimePct, 0)}%</span>, sort: (r) => r.onTimePct, exportValue: (r) => Math.round(r.onTimePct ?? 0) },
    { key: 'trend', header: 'Trend', align: 'right', cell: (r) => <Trend v={r.trend} />, sort: (r) => r.trend, exportValue: (r) => (r.trend === null ? '' : Math.round(r.trend * 10) / 10) },
  ];

  const podium: PodiumItem[] =
    tab === 'orgs'
      ? rows.slice(0, 3).map((r) => ({ key: r.org.id, rank: r.rank, tied: r.tied, name: r.org.shortName, sub: `${r.org.type} · ${regionName(r.org.regionId)}`, qi: r.qi, score: r.score, onTime: r.onTimePct, trend: r.trend, onClick: () => openOrg(r.org.id) }))
      : regRows.slice(0, 3).map((r) => ({
          key: r.region.id,
          rank: r.rank,
          tied: r.tied,
          name: r.region.name,
          sub: `${r.orgs} ta AKM`,
          qi: r.qi,
          score: r.score,
          onTime: r.onTimePct,
          trend: r.trend,
          onClick: base === 'leader' ? () => router.push(`/leader/regions/${r.region.id}`) : undefined,
        }));

  const levelTabs =
    tab === 'orgs' ? (
      <FilterTabs
        value={level}
        onValueChange={setLevel}
        label="AKM darajasi"
        options={[
          { value: 'all', label: 'Barchasi' },
          { value: 'region', label: 'Viloyat' },
          { value: 'district', label: 'Tuman' },
        ]}
      />
    ) : null;

  return (
    <div className="space-y-6">
      <PageTitle>Reyting</PageTitle>
      {/* ── amallar qatori ── */}
      <div className="flex flex-wrap items-center gap-2.5">
        <Select value={campaign.id} onValueChange={setCampaignId}>
          <SelectTrigger className="h-10 w-72 max-w-full gap-2 pl-3 font-medium" aria-label="Hisobot yuborish">
            <Trophy className="size-4! text-muted-foreground" />
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {usable.map((c) => (
              <SelectItem key={c.id} value={c.id}>
                {c.title}
                {!isCampaignFinal(c, now) && <span className="ml-1 text-[12px] text-[var(--tone-amber-fg)]">· dastlabki</span>}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
        {!final && <ProvisionalBadge state={periodState(src, campaign.period)} acceptedOnly={acceptedOnly} />}
        <Popover>
          <PopoverTrigger asChild>
            <Button variant="outline" size="icon" aria-label="Sifat indeksi qanday hisoblanadi?" title="Sifat indeksi qanday hisoblanadi?">
              <Info />
            </Button>
          </PopoverTrigger>
          <PopoverContent align="start" className="w-80 text-[13px]">
            <div className="font-semibold">Sifat indeksi qanday hisoblanadi?</div>
            <div className="mt-1.5 rounded-lg bg-secondary px-2.5 py-2 font-mono text-[12px]">0.3 × to&apos;liqlik% + 0.5 × muvofiqlik (ball) + 0.2 × o&apos;z vaqtida%</div>
            <div className="mt-2 text-muted-foreground">
              Trend — shu davriylikdagi oldingi hisobot yuborishga ({prevCampaign ? prevCampaign.title : final ? "yo'q" : "hisobot yuborish yopilgach"}) nisbatan ball o&apos;zgarishi; ochiq hisobot yuborish uchun
              ko&apos;rsatilmaydi.
            </div>
            <div className="mt-2 text-muted-foreground">
              O&apos;rin — raqobat usulida: ko&apos;rsatilgan indeks teng bo&apos;lsa ball, o&apos;z vaqtida % va erta yuborish solishtiriladi; hammasi teng bo&apos;lsa o&apos;rin umumiy («=2»).
            </div>
            <div className="mt-2 text-muted-foreground">Kartani yoki qatorni bosing — batafsil sahifa ochiladi.</div>
          </PopoverContent>
        </Popover>
        <FilterTabs
          value={tab}
          onValueChange={setTab}
          label="Reyting kesimi"
          className="ml-auto"
          options={[
            { value: 'orgs', label: <>AKMlar <span className="ml-1 text-[12px] text-muted-foreground tabular">{rows.length}</span></> },
            { value: 'regions', label: <>Hududlar <span className="ml-1 text-[12px] text-muted-foreground tabular">{regRows.length}</span></> },
          ]}
        />
      </div>
      <div className={cn('space-y-6 transition-opacity', data.loading && data.value && 'pointer-events-none opacity-50')} aria-busy={data.loading}>
        {data.value ? (
          <Podium items={podium} />
        ) : (
          // yuklanayotganda ham shohsupa joyi band — kontent paydo bo'lganda jadval pastga sakramaydi
          <div className="grid gap-4 md:grid-cols-3 md:items-end" aria-hidden>
            <div className="h-[295px] animate-pulse rounded-2xl border bg-secondary/60" />
            <div className="h-[330px] animate-pulse rounded-2xl border bg-secondary/60" />
            <div className="h-[295px] animate-pulse rounded-2xl border bg-secondary/60" />
          </div>
        )}
        {tab === 'orgs' ? (
          <DataTable
            rows={rows}
            columns={orgCols}
            rowKey={(r) => r.org.id}
            loading={data.loading && !data.value}
            searchText={(r) => r.org.name}
            searchPlaceholder="AKM nomi bo'yicha qidirish…"
            exportName="reyting_akm"
            rowHref={(r) => orgHref(r.org.id)}
            primaryColumn="org"
            toolbar={
              <div className="flex min-w-0 flex-wrap items-center gap-3">
                <h2 className="text-[16px] leading-6 font-semibold tracking-[-0.01em]">AKMlar reytingi</h2>
                {levelTabs}
              </div>
            }
            dense
          />
        ) : (
          <DataTable
            rows={regRows}
            columns={regCols}
            rowKey={(r) => r.region.id}
            loading={data.loading && !data.value}
            exportName="reyting_hududlar"
            rowHref={base === 'leader' ? (r) => `/leader/regions/${r.region.id}` : undefined}
            primaryColumn="region"
            toolbar={<h2 className="text-[16px] leading-6 font-semibold tracking-[-0.01em]">Hududlar reytingi</h2>}
          />
        )}
      </div>
    </div>
  );
}
