'use client';

// R1. Respublika paneli (Trendora "Dashboard"): amallar qatori (davr, filtr, eksport), 4 ta asosiy KPI,
// ko'rsatkich dinamikasi (yillar kesimida choraklar), boshqa KPI kartalari, hududlar xaritasi + kesim,
// yetakchi/quyi hududlar jadvali va anomaliyalar.

import { useMemo, useRef, useState, type ReactNode } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import {
  AlertTriangle,
  Award,
  BookOpen,
  CalendarDays,
  ChevronRight,
  DoorOpen,
  Download,
  Library,
  ScanLine,
  Timer,
  TrendingDown,
  TrendingUp,
  Trophy,
  UserRound,
  Users,
} from 'lucide-react';
import type { Tone } from '@/components/common/badges';
import type { Organization, PeriodKey } from '@/types';
import { cn } from '@/lib/utils';
import { Button } from '@/components/ui/button';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { FilterTabs } from '@/components/common/FilterTabs';
import { Section, PageTitle } from '@/components/common/PageHeader';
import { KpiCard } from '@/components/common/KpiCard';
import { Bar, OrgAvatar } from '@/components/common/visual';
import { EmptyState, PageSkeleton } from '@/components/common/states';
import { ScoreBadge } from '@/components/common/badges';
import { Legend } from '@/components/charts/chart-kit';
import { MapLegend, MapTooltip, UzMap, sequentialColor } from '@/components/map/UzMap';
import { DataFilter, PeriodPicker } from '@/components/leader/PeriodPicker';
import { SmoothChart } from '@/components/leader/SmoothChartLazy';
import { DeltaPill, RankBadge } from '@/components/leader/DeltaPill';
import { ProvisionalBadge, ProvisionalCallout } from '@/components/leader/DataStatus';
import { useDeferred, useOrgs, useRegions, useSource } from '@/services/hooks';
import { useDataFilter } from '@/services/dataFilter';
import {
  anomalies,
  availablePeriods,
  campaignFor,
  compareScope,
  comparablePrevious,
  defaultPeriod as pickDefaultPeriod,
  isCampaignFinal,
  nowOf,
  orgQuality,
  periodState,
  populationOf,
  rankRows,
  ratingRows,
  regionRating,
  scopeKpis,
  type Src,
} from '@/services/analytics';
import { KPI_BY_CODE, KPIS, deltaOf, deltaUnitOf, kpiDelta } from '@/lib/kpi';
import { fmtInt, fmtNum } from '@/lib/format';
import { parsePeriod, periodShort } from '@/lib/periods';

// boshqa KPI kartalari (intizom va sifat — yuqoridagi asosiy kartalarda)
const CARD_KPIS = ['fund', 'visits', 'loans', 'pages', 'events', 'staff'];
const CARD_STYLE: Record<string, { icon: typeof Library; accent: Tone }> = {
  fund: { icon: Library, accent: 'violet' },
  users: { icon: Users, accent: 'blue' },
  visits: { icon: DoorOpen, accent: 'violet' },
  loans: { icon: BookOpen, accent: 'amber' },
  pages: { icon: ScanLine, accent: 'green' },
  events: { icon: CalendarDays, accent: 'blue' },
  staff: { icon: UserRound, accent: 'violet' },
};
const MAP_METRICS = ['quality', 'score', 'discipline', 'users', 'visits', 'fund', 'coverage', 'visits_per_user', 'turnover'];
// yillar seriyasi ranglari: eng so'nggi yil — ko'k, oldingisi — binafsha, undan oldingisi — sariq
const YEAR_COLORS = ['var(--series-3)', 'var(--series-1)', 'var(--series-2)'];

/** katta sonlarni qisqartirish: 12 345 678 → 12,3 mln */
function compact(v: number | null | undefined) {
  if (v === null || v === undefined) return '—';
  if (Math.abs(v) >= 1e6) return `${fmtNum(v / 1e6, 1)} mln`;
  if (Math.abs(v) >= 1e4) return `${fmtNum(v / 1e3, 0)} ming`;
  return fmtInt(v);
}

export default function LeaderDashboard() {
  const router = useRouter();
  const src = useSource() as unknown as Src;
  const orgs = useOrgs();
  const regions = useRegions();
  const periods = useMemo(() => availablePeriods(src), [src]);
  const monitored = useMemo(() => orgs.filter((o) => o.level !== 'national' && o.status === 'active'), [orgs]);
  // standart — eng so'nggi yakunlangan davr (ochiq e'lon dastlabki ma'lumot sifatida tanlanadi)
  const defaultPeriod = useMemo(() => pickDefaultPeriod(src, periods) ?? periods.at(-1)!, [src, periods]);
  const [period, setPeriod] = useState<PeriodKey | null>(null);
  const p = period ?? defaultPeriod;
  const pState = useMemo(() => periodState(src, p), [src, p]);
  const isProvisional = useMemo(() => (x: PeriodKey) => !periodState(src, x).final, [src]);
  const [acceptedOnly, setAcceptedOnly] = useDataFilter();
  const [metric, setMetric] = useState('quality');
  const [trendKpi, setTrendKpi] = useState('users');
  const [rankTab, setRankTab] = useState<'top' | 'bottom'>('top');
  const [hover, setHover] = useState<{ id: string; x: number; y: number; w: number } | null>(null);
  const mapBox = useRef<HTMLDivElement>(null);

  const main = useDeferred(() => {
    const pop = populationOf(regions, orgs, {});
    // taqqoslash — ikkala davrda ham ma'lumoti bor bir xil AKMlar to'plami bo'yicha (ikkala tomonga)
    const cmp = compareScope(src, p, comparablePrevious(p), monitored, pop, acceptedOnly);
    const cur = cmp.cur;
    const c = campaignFor(src, p);
    const rows = c ? ratingRows(src, c, monitored) : [];
    const regionRows = regionRating(rows, regions);
    const regionKpis = Object.fromEntries(
      regions.map((r) => [r.id, scopeKpis(src, p, monitored.filter((o) => o.regionId === r.id), r.population, acceptedOnly).kpis]),
    );
    return { cur, cmp, rows, regionRows, regionKpis };
  }, [src, p, acceptedOnly, monitored, regions]);

  // choraklar kesimidagi barcha KPI (dinamika grafigi va kartalardagi trend chizig'i uchun)
  const quarterly = useDeferred(() => {
    const qs = periods.filter((x) => x.includes('Q'));
    const pop = populationOf(regions, orgs, {});
    return qs.map((q) => ({ key: q, period: periodShort(q), kpis: scopeKpis(src, q, monitored, pop, acceptedOnly).kpis }));
  }, [src, periods, monitored, regions, acceptedOnly]);

  // anomaliyalar faqat yakunlangan ma'lumot bo'yicha: ochiq e'lon (dastlabki raqamlar) sakrash yoki "past ball" bermasligi kerak.
  // Tanlangan davr hali ochiq bo'lsa — eng so'nggi yakunlangan davr olinadi.
  const anomalyPeriod = pState.final ? p : periodState(src, defaultPeriod).final ? defaultPeriod : null;
  const anomal = useDeferred(
    () => ({
      period: anomalyPeriod,
      jumps: anomalyPeriod ? anomalies(src, anomalyPeriod, monitored).slice(0, 12) : [],
      low: persistentLowFinal(src, monitored).slice(0, 6),
    }),
    [src, anomalyPeriod, monitored],
  );

  if (main.loading && !main.value) return <PageSkeleton rows={2} />;
  if (!main.value) return <EmptyState title="Ma'lumot yo'q" />;
  const { cur, cmp, regionRows, regionKpis } = main.value;
  const prevP = comparablePrevious(p);

  const metricVal = (rid: string) => (metric === 'score' ? regionRows.find((x) => x.region.id === rid)?.score ?? null : regionKpis[rid]?.[metric] ?? null);
  const vals = regions.map((r) => metricVal(r.id)).filter((x): x is number => x !== null);
  const min = vals.length ? Math.min(...vals) : 0;
  const max = vals.length ? Math.max(...vals) : 0;
  const metricLabel = metric === 'score' ? "O'rtacha ball" : KPI_BY_CODE[metric].name;
  const fmtMetric = (v: number | null) => (v === null ? '—' : metric === 'score' || metric === 'quality' ? fmtNum(v, 1) : KPI_BY_CODE[metric]?.unit === '%' ? `${fmtNum(v, 1)}%` : KPI_BY_CODE[metric]?.decimals ? fmtNum(v, KPI_BY_CODE[metric].decimals) : fmtInt(v));
  const tColor = (v: number | null) => (v === null ? undefined : sequentialColor(max === min ? 0.6 : (v - min) / (max - min)));
  const segments = regions
    .map((r) => ({ region: r, v: metricVal(r.id) }))
    .sort((a, b) => (b.v ?? -Infinity) - (a.v ?? -Infinity));
  // raqobat usulidagi o'rin: teng natijalar bir xil o'rinni oladi ("=2")
  const ranked = rankRows(regionRows.filter((r) => r.qi !== null));
  const rankList = rankTab === 'top' ? ranked.slice(0, 5) : ranked.slice(-5).reverse();

  // o'zgarish — taqqoslangan (bir xil) to'plam bo'yicha; foizli KPI — p.p., ball — ball, qolganlari — nisbiy %
  const delta = (code: string) => kpiDelta(code, cmp.matchedCur[code], cmp.matchedPrev[code]).value;
  const matchNote = `${fmtInt(cmp.matched)} ta AKM bo'yicha taqqoslandi`;
  const sparkOf = (code: string) => {
    const s = (quarterly.value ?? []).map((x) => x.kpis[code]).filter((v): v is number => v !== null && v !== undefined);
    return s.length >= 2 ? s : undefined;
  };

  const discipline = cur.kpis.discipline;
  const quality = cur.kpis.quality;
  const cov = cur.coverage.expected ? cur.coverage.included / cur.coverage.expected : 0;
  const anomalyCount = anomal.value ? anomal.value.jumps.length + anomal.value.low.length : null;

  // dinamika: yillar kesimida choraklar (x — chorak, chiziq — yil)
  const tk = KPI_BY_CODE[trendKpi];
  const qList = (quarterly.value ?? []).map((x) => ({ ...parsePeriod(x.key), v: x.kpis[trendKpi] }));
  const years = [...new Set(qList.map((x) => x.year))].sort().slice(-3);
  const trendData = [1, 2, 3, 4].map((n) => ({
    x: `${n}-chorak`,
    ...Object.fromEntries(years.map((y) => [`y${y}`, qList.find((q) => q.year === y && q.n === n)?.v ?? null])),
  }));
  const withVal = qList.filter((x) => x.v !== null && x.v !== undefined);
  const lastQ = withVal.at(-1) ?? null;
  const prevQ = withVal.at(-2) ?? null;
  const yoyQ = lastQ ? qList.find((x) => x.year === lastQ.year - 1 && x.n === lastQ.n && x.v !== null && x.v !== undefined) ?? null : null;
  const trendUnit = deltaUnitOf(trendKpi);
  const trendChange = lastQ && prevQ ? deltaOf(lastQ.v, prevQ.v, trendUnit) : null;
  const yoyChange = lastQ && yoyQ ? deltaOf(lastQ.v, yoyQ.v, trendUnit) : null;
  const yearSeries = years.map((y, i) => ({ key: `y${y}`, name: `${y}-yil`, color: YEAR_COLORS[YEAR_COLORS.length - years.length + i], area: i === years.length - 1 || years.length < 3 }));
  const fmtTrend = (v: number) => fmtNum(v, tk.decimals);

  const hovered = hover ? regions.find((r) => r.id === hover.id) : null;
  const hoveredRow = hover ? regionRows.find((r) => r.region.id === hover.id) : null;

  return (
    <div className="space-y-6">
      <PageTitle>Respublika paneli</PageTitle>
      {/* ── amallar qatori ── */}
      <div className="flex flex-wrap items-center gap-2.5">
        <PeriodPicker periods={periods} value={p} onChange={setPeriod} provisional={isProvisional} />
        <ProvisionalBadge state={pState} acceptedOnly={acceptedOnly} />
        <span className="hidden min-w-0 text-[13px] text-muted-foreground lg:inline">
          <b className="font-semibold text-foreground tabular">
            {fmtInt(cur.coverage.included)}/{fmtInt(cur.coverage.expected)}
          </b>{' '}
          hisobot {acceptedOnly ? 'qabul qilingan' : 'yuborilgan'} · taqqoslash: {periodShort(prevP)}
        </span>
        <div className="flex flex-wrap items-center gap-2.5 max-sm:w-full max-sm:[&>*:last-child]:flex-1 sm:ml-auto">
          <DataFilter acceptedOnly={acceptedOnly} onAcceptedOnly={setAcceptedOnly} />
          <Button asChild variant="outline" className="hidden sm:inline-flex">
            <Link href="/leader/rating">
              <Trophy /> Reyting
            </Link>
          </Button>
          <Button asChild>
            <Link href="/leader/exports">
              <Download /> Eksport
            </Link>
          </Button>
        </div>
      </div>

      <ProvisionalCallout state={pState} acceptedOnly={acceptedOnly} onPickFinal={period && period !== defaultPeriod ? () => setPeriod(null) : undefined} />

      {/* ── asosiy 4 KPI ── */}
      <div className="grid grid-cols-2 gap-3 sm:gap-4 xl:grid-cols-4">
        <KpiCard
          className="fade-in-up"
          icon={<Timer />}
          accent="green"
          label="Hisobot intizomi"
          value={discipline === null ? '—' : `${fmtNum(discipline, 1)}%`}
          delta={delta('discipline')}
          deltaUnit="p.p."
          sub={`${periodShort(prevP)} ga nisbatan`}
          info={<KpiInfo code="discipline" prevLabel={periodShort(prevP)} cur={cmp.matchedCur.discipline} prev={cmp.matchedPrev.discipline} note="Butun qamrov bo'yicha; muddati kelmagan shakllar hisobga olinmaydi" />}
        />
        <KpiCard
          className="fade-in-up"
          icon={<Award />}
          accent="violet"
          label="O'rtacha sifat indeksi"
          value={quality === null ? '—' : fmtNum(quality, 1)}
          delta={delta('quality')}
          deltaUnit="ball"
          sub="100 balllik shkala"
          info={<KpiInfo code="quality" prevLabel={periodShort(prevP)} cur={cmp.matchedCur.quality} prev={cmp.matchedPrev.quality} note="Ikkala hisobot yuborishda ham baholangan AKMlar bo'yicha" />}
        />
        <KpiCard
          className="fade-in-up"
          icon={<Users />}
          accent="blue"
          label="Foydalanuvchilar"
          value={compact(cur.kpis.users)}
          delta={delta('users')}
          sub={`${fmtNum(cov * 100, 0)}% hisobot · ${matchNote}`}
          spark={sparkOf('users')}
          info={<KpiInfo code="users" prevLabel={periodShort(prevP)} cur={cmp.matchedCur.users} prev={cmp.matchedPrev.users} note={`${matchNote} (${fmtInt(cmp.total)} tadan)`} />}
        />
        <KpiCard
          className="fade-in-up"
          icon={<AlertTriangle />}
          accent="amber"
          tone={anomalyCount ? 'warn' : undefined}
          label="Anomaliyalar"
          value={anomalyCount === null ? '…' : anomalyCount}
          sub={anomalyCount ? "e'tibor talab qiladi" : 'aniqlanmadi'}
          href="#anomaliyalar"
        />
      </div>

      {/* ── dinamika grafigi ── */}
      <Section
        title="Ko'rsatkichlar dinamikasi"
        actions={
          <Select value={trendKpi} onValueChange={setTrendKpi}>
            <SelectTrigger size="sm" className="w-44 sm:w-60" aria-label="Dinamika ko'rsatkichi">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {KPIS.filter((k) => !['discipline', 'quality', 'subscriptions', 'staff', 'vacancy', 'specialists'].includes(k.code)).map((k) => (
                <SelectItem key={k.code} value={k.code}>
                  {k.name}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        }
      >
        <div className="mb-4 flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
          <div className="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-1.5">
            <span className="text-[28px] leading-none font-semibold tracking-[-0.02em] tabular">{lastQ ? fmtTrend(lastQ.v!) : '—'}</span>
            {trendChange !== null && <DeltaPill value={trendChange} goodWhenUp={tk.higherIsBetter} suffix={trendUnit === '%' ? '%' : ` ${trendUnit}`} />}
            <span className="text-[13px] text-muted-foreground">
              {tk.unit} · {lastQ ? `${lastQ.year}-yil ${lastQ.n}-chorak` : ''}
              {yoyChange !== null && (
                <>
                  {' · '}o&apos;tgan yilga nisbatan{' '}
                  <b className={cn('font-semibold tabular', (yoyChange >= 0) === tk.higherIsBetter ? 'text-[var(--tone-green-fg)]' : 'text-[var(--tone-rose-fg)]')}>
                    {yoyChange > 0 ? '+' : ''}
                    {fmtNum(yoyChange, 1)}
                    {trendUnit === '%' ? '%' : ` ${trendUnit}`}
                  </b>
                </>
              )}
            </span>
          </div>
          <Legend items={yearSeries.map((s) => ({ label: s.name, color: s.color }))} />
        </div>
        {quarterly.value ? (
          <SmoothChart data={trendData} xKey="x" series={yearSeries} highlight={lastQ ? `${lastQ.n}-chorak` : null} height={300} format={fmtTrend} tooltipTitle={(l) => `${tk.name} · ${l}`} />
        ) : (
          <div className="skeleton-shimmer h-[300px] rounded-xl" />
        )}
        <p className="mt-3 text-[12px] text-[var(--color-text-faint)]">
          Flow ko&apos;rsatkichlar — chorak ichidagi qiymat, stock — chorak oxiriga holati. {acceptedOnly ? 'Qabul qilingan' : 'Yuborilgan'} hisobotlar asosida; ajratilgan ustun — oxirgi chorak.
        </p>
      </Section>

      {/* ── boshqa KPI kartalari ── */}
      <div className="grid grid-cols-2 gap-3 sm:gap-4 xl:grid-cols-3">
        {CARD_KPIS.map((code) => {
          const k = KPI_BY_CODE[code];
          const v = cur.kpis[code];
          const vac = code === 'staff' ? cur.kpis.vacancy : null;
          const I = CARD_STYLE[code].icon;
          return (
            <KpiCard
              key={code}
              className="fade-in-up"
              icon={<I />}
              accent={CARD_STYLE[code].accent}
              label={k.name}
              value={v === null ? '—' : k.unit === '%' ? `${fmtNum(v, 1)}%` : k.decimals ? fmtNum(v, k.decimals) : fmtInt(v)}
              delta={delta(code)}
              deltaUnit={deltaUnitOf(code)}
              deltaGoodWhenUp={k.higherIsBetter}
              sub={vac !== null ? `vakansiya ${fmtNum(vac, 1)}%` : k.unit}
              spark={sparkOf(code)}
              info={<KpiInfo code={code} prevLabel={periodShort(prevP)} cur={cmp.matchedCur[code]} prev={cmp.matchedPrev[code]} note={matchNote} trend />}
            />
          );
        })}
      </div>

      {/* ── xarita + hududlar kesimi ── */}
      <div className="grid gap-5 xl:grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)]">
        <Section
          title="Hududlar xaritasi"
          actions={
            <Select value={metric} onValueChange={setMetric}>
              <SelectTrigger size="sm" className="w-44 sm:w-56" aria-label="Xarita ko'rsatkichi">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {MAP_METRICS.map((m) => (
                  <SelectItem key={m} value={m}>
                    {m === 'score' ? "O'rtacha ball" : KPI_BY_CODE[m].name}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          }
        >
          <div ref={mapBox} className="relative" onMouseLeave={() => setHover(null)}>
            <UzMap
              regions={regions}
              fill={(id) => tColor(metricVal(id))}
              selected={hover?.id}
              onHover={(id, e) => {
                const box = mapBox.current?.getBoundingClientRect();
                setHover(id && e && box ? { id, x: e.clientX - box.left, y: e.clientY - box.top, w: box.width } : null);
              }}
              onClick={(id) => router.push(`/leader/organizations?region=${id}`)}
              regionLabel={(id) => `${regions.find((r) => r.id === id)?.name ?? id}: ${metricLabel} ${fmtMetric(metricVal(id))}`}
              height={420}
            />
            {hover && hovered && (
              <MapTooltip
                x={hover.x}
                y={hover.y}
                containerWidth={hover.w}
                title={hovered.name}
                rows={[
                  { label: metricLabel, value: fmtMetric(metricVal(hover.id)), color: tColor(metricVal(hover.id)) },
                  { label: "O'rtacha ball", value: fmtNum(hoveredRow?.score ?? null, 1) },
                  { label: 'Sifat indeksi', value: fmtNum(hoveredRow?.qi ?? null, 1) },
                  { label: 'Foydalanuvchilar', value: fmtInt(regionKpis[hover.id]?.users) },
                ]}
                hint="Bosing — hudud pasporti"
              />
            )}
          </div>
          <MapLegend className="mt-4 border-t pt-4" label={metricLabel} min={fmtMetric(vals.length ? min : null)} max={fmtMetric(vals.length ? max : null)} />
        </Section>

        <Section title="Hududlar kesimi" description={metricLabel} bodyClassName="p-0">
          {/* pastki qismi yumshoq so'nadi — ro'yxat aylantirilishini bildiradi */}
          <ul className="max-h-[520px] divide-y overflow-y-auto [mask-image:linear-gradient(180deg,#000_calc(100%-40px),transparent)] pb-6">
            {segments.map(({ region, v }) => (
              <li key={region.id}>
                <button type="button" onClick={() => router.push(`/leader/organizations?region=${region.id}`)} className="group block w-full px-5 py-3 text-left transition-colors hover:bg-secondary/60">
                  <span className="flex items-center gap-2.5 text-[14px]">
                    <span className="size-2.5 shrink-0 rounded-[3px]" style={{ background: tColor(v) ?? 'var(--chart-grid)' }} />
                    <span className="min-w-0 flex-1 truncate">{region.shortName}</span>
                    <span className="shrink-0 text-[13px] text-muted-foreground tabular">{fmtMetric(v)}</span>
                  </span>
                  <Bar value={v === null || !max ? 0 : v / max} className="mt-2" />
                </button>
              </li>
            ))}
          </ul>
        </Section>
      </div>

      {/* ── yetakchi / quyi hududlar + anomaliyalar ── */}
      <div className="grid gap-5 xl:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)]">
        <Section
          title="Hududlar reytingi"
          description="Sifat indeksi bo'yicha"
          bodyClassName="p-0"
          actions={
            <>
              <FilterTabs
                value={rankTab}
                onValueChange={setRankTab}
                label="Reyting bo'lagi"
                options={[
                  { value: 'top', label: 'Yetakchi 5' },
                  { value: 'bottom', label: 'Quyi 5' },
                ]}
              />
              <Button asChild variant="outline" size="icon-sm" aria-label="To'liq reyting">
                <Link href="/leader/rating">
                  <ChevronRight />
                </Link>
              </Button>
            </>
          }
        >
          <div className="overflow-x-auto px-4 pt-4 pb-2">
            <table className="w-full border-separate border-spacing-0 text-[14px]">
              <thead>
                <tr className="[&>th]:h-10 [&>th]:border-y [&>th]:bg-secondary [&>th]:px-3 [&>th]:text-[13px] [&>th]:font-medium [&>th]:whitespace-nowrap [&>th]:text-muted-foreground [&>th:first-child]:rounded-l-[10px] [&>th:first-child]:border-l [&>th:last-child]:rounded-r-[10px] [&>th:last-child]:border-r">
                  <th className="w-10 text-left">#</th>
                  <th className="text-left">Hudud</th>
                  <th className="text-right">Ball</th>
                  <th className="text-right">Sifat indeksi</th>
                  <th className="hidden text-right sm:table-cell">O&apos;z vaqtida</th>
                  <th className="hidden text-right md:table-cell">Trend</th>
                </tr>
              </thead>
              <tbody>
                {rankList.map((r) => (
                  <tr
                    key={r.region.id}
                    onClick={(e) => {
                      if ((e.target as HTMLElement).closest('a')) return;
                      router.push(`/leader/organizations?region=${r.region.id}`);
                    }}
                    className="cursor-pointer transition-colors hover:[&>td]:bg-secondary/60 [&>td]:border-b [&>td]:px-3 [&>td]:py-3 [&:last-child>td]:border-b-0"
                  >
                    <td>
                      <RankBadge rank={r.rank} tied={r.tied} />
                    </td>
                    <td className="max-w-0 min-w-36">
                      {/* klaviatura va ekran o'quvchi uchun haqiqiy havola; qatorning qolgan qismi sichqoncha uchun */}
                      <Link href={`/leader/organizations?region=${r.region.id}`} className="-m-1 flex min-w-0 items-center gap-2.5 rounded-md p-1 outline-none focus-visible:ring-3 focus-visible:ring-ring/50">
                        <OrgAvatar name={r.region.name} size="sm" />
                        <span className="min-w-0">
                          <span className="block truncate font-medium">{r.region.shortName}</span>
                          <span className="block truncate text-[12px] text-muted-foreground">{r.orgs} ta AKM</span>
                        </span>
                      </Link>
                    </td>
                    <td className="text-right">
                      <ScoreBadge score={r.score === null ? null : Math.round(r.score * 10) / 10} />
                    </td>
                    <td className="text-right">
                      <span className="inline-flex items-center justify-end gap-2.5">
                        <Bar value={(r.qi ?? 0) / 100} tone="auto" className="hidden w-16 lg:block" />
                        <span className="w-9 font-semibold tabular">{fmtNum(r.qi, 1)}</span>
                      </span>
                    </td>
                    <td className="hidden text-right tabular sm:table-cell">{r.onTimePct === null ? '—' : `${fmtNum(r.onTimePct, 0)}%`}</td>
                    <td className="hidden text-right md:table-cell">
                      <DeltaPill value={r.trend} suffix="" signed />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Section>

        <div id="anomaliyalar" className="min-w-0 scroll-mt-24">
          <Section
            className="h-full"
            title="Anomaliyalar"
            description={
              anomal.value?.period
                ? `±30% sakrashlar (${periodShort(anomal.value.period)} / ${periodShort(comparablePrevious(anomal.value.period))}) va doimiy past ball — yakunlangan hisobot yuborishlar`
                : "Doimiy past ball — yakunlangan hisobot yuborishlar bo'yicha"
            }
            bodyClassName="p-0"
            actions={
              anomal.value && anomalyCount ? (
                <div className="flex items-center gap-1.5">
                  {anomal.value.low.length > 0 && <span className="inline-flex h-[22px] items-center rounded-full bg-[var(--tone-rose-bg)] px-2 text-[12px] font-medium text-[var(--tone-rose-fg)] tabular">{anomal.value.low.length} past ball</span>}
                  {anomal.value.jumps.length > 0 && <span className="inline-flex h-[22px] items-center rounded-full bg-[var(--tone-amber-bg)] px-2 text-[12px] font-medium text-[var(--tone-amber-fg)] tabular">{anomal.value.jumps.length} sakrash</span>}
                </div>
              ) : undefined
            }
          >
            {!anomal.value ? (
              <div className="p-5">
                <div className="skeleton-shimmer h-40 rounded-xl" />
              </div>
            ) : anomal.value.jumps.length === 0 && anomal.value.low.length === 0 ? (
              <div className="p-5">
                <EmptyState title="Anomaliya topilmadi" description="Tanlangan davrda keskin o'zgarishlar va doimiy past ball qayd etilmagan." className="border-0" />
              </div>
            ) : (
              <ul className="max-h-[400px] divide-y overflow-y-auto">
                {anomal.value.low.map((x) => (
                  <AnomalyRow
                    key={x.org.id}
                    name={x.org.shortName}
                    icon={<TrendingDown />}
                    severe
                    text={<span className="text-[var(--tone-rose-fg)]">Doimiy past ball — oxirgi {x.scores.length} ta hisobot yuborish</span>}
                    right={
                      <span className="hidden items-center gap-1 sm:flex">
                        {x.scores.map((s, i) => (
                          <ScoreBadge key={i} score={s} />
                        ))}
                      </span>
                    }
                    onClick={() => router.push(`/leader/organizations?org=${x.org.id}`)}
                  />
                ))}
                {anomal.value.jumps.map((a) => {
                  const severe = Math.abs(a.change) >= 60;
                  return (
                    <AnomalyRow
                      key={a.org.id + a.kpi}
                      name={a.org.shortName}
                      icon={a.change > 0 ? <TrendingUp /> : <TrendingDown />}
                      severe={severe}
                      text={
                        <span className="tabular">
                          {a.label}: {fmtInt(a.prev)} → {fmtInt(a.cur)}
                        </span>
                      }
                      right={
                        <span
                          className={cn(
                            'inline-flex h-[22px] shrink-0 items-center rounded-full px-2 text-[12px] font-semibold tabular',
                            severe ? 'bg-[var(--tone-rose-bg)] text-[var(--tone-rose-fg)]' : 'bg-[var(--tone-amber-bg)] text-[var(--tone-amber-fg)]',
                          )}
                        >
                          {a.change > 0 ? '+' : ''}
                          {fmtNum(a.change, 0)}%
                        </span>
                      }
                      onClick={() => router.push(`/leader/organizations?org=${a.org.id}`)}
                    />
                  );
                })}
              </ul>
            )}
          </Section>
        </div>
      </div>
    </div>
  );
}

function KpiInfo({ code, cur, prev, prevLabel, note, trend }: { code: string; cur?: number | null; prev: number | null | undefined; prevLabel: string; note?: string; trend?: boolean }) {
  const k = KPI_BY_CODE[code];
  const f = (v: number | null | undefined) => (v === null || v === undefined ? '—' : `${fmtNum(v, k.decimals)}${k.unit === '%' ? '%' : ''}`);
  const unit = deltaUnitOf(code);
  return (
    <div className="space-y-1">
      <div className="font-semibold">{k.name}</div>
      <div className="font-mono text-[11px]">{k.formula}</div>
      <div className="text-muted-foreground">{k.description}</div>
      <div className="text-muted-foreground">
        Taqqoslash ({prevLabel} → joriy): {f(prev)} → {f(cur)}
      </div>
      {note && <div className="text-muted-foreground">{note}.</div>}
      <div className="text-muted-foreground">O&apos;zgarish: {unit === 'p.p.' ? 'foiz punktida (f.p.)' : unit === 'ball' ? 'ballda' : 'nisbiy, %'}.</div>
      {trend && <div className="text-muted-foreground">Chiziq — choraklar bo&apos;yicha trend.</div>}
    </div>
  );
}

function AnomalyRow({ name, icon, severe, text, right, onClick }: { name: string; icon: ReactNode; severe: boolean; text: ReactNode; right: ReactNode; onClick: () => void }) {
  return (
    <li>
      <button type="button" className="group flex w-full items-center gap-3 px-5 py-3 text-left transition-colors hover:bg-secondary/60" onClick={onClick}>
        <span className="relative shrink-0">
          <OrgAvatar name={name} size="md" />
          <span className={cn('absolute -right-1 -bottom-1 flex size-4 items-center justify-center rounded-full text-white ring-2 ring-card [&_svg]:size-2.5', severe ? 'bg-[var(--status-bad)]' : 'bg-[var(--status-mid)]')}>{icon}</span>
        </span>
        <span className="min-w-0 flex-1">
          <span className="block truncate text-[14px] font-medium">{name}</span>
          <span className="block truncate text-[12.5px] text-muted-foreground">{text}</span>
        </span>
        {right}
        <ChevronRight className="size-4 shrink-0 text-[var(--color-text-faint)] transition group-hover:translate-x-0.5 group-hover:text-foreground" />
      </button>
    </li>
  );
}

/** Oxirgi `limit` ta YAKUNLANGAN e'londa ham balli 80 dan past bo'lgan AKMlar (ochiq e'lon hisobga olinmaydi) */
function persistentLowFinal(src: Src, orgs: Organization[], limit = 3) {
  const now = nowOf(src);
  const cs = Object.values(src.state.campaigns)
    .filter((c) => c.status !== 'draft' && isCampaignFinal(c, now))
    .sort((a, b) => b.opensAt.localeCompare(a.opensAt))
    .slice(0, limit);
  if (!cs.length) return [];
  return orgs
    .map((org) => ({ org, scores: cs.map((c) => orgQuality(src, c, org.id).score) }))
    .filter((x) => x.scores.every((v) => v !== null && v < 80));
}
