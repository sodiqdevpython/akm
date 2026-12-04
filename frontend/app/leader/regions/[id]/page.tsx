'use client';

// R2. Hudud sahifasi (Trendora): profil kartasi, KPI kartalari, xarita (AKM nuqtalari), ball taqsimoti
// va hudud AKMlari jadvali.

import { useMemo, useState } from 'react';
import { useParams, useRouter } from 'next/navigation';
import { ArrowLeft, Award, BookOpen, Building2, CalendarDays, CheckCircle2, DoorOpen, Library, MapPinned, Target, Timer, Users } from 'lucide-react';
import type { PeriodKey } from '@/types';
import type { Tone } from '@/components/common/badges';
import { Button } from '@/components/ui/button';
import { Section } from '@/components/common/PageHeader';
import { KpiCard } from '@/components/common/KpiCard';
import { Bar, OrgAvatar, ProgressRing } from '@/components/common/visual';
import { EntityHeader } from '@/components/leader/EntityHeader';
import { DataTable, type Column } from '@/components/common/DataTable';
import { ErrorState, PageSkeleton } from '@/components/common/states';
import { ScoreBadge, StatusBadge } from '@/components/common/badges';
import { UzMap } from '@/components/map/UzMap';
import { AcceptedToggle, PeriodPicker } from '@/components/leader/PeriodPicker';
import { ProvisionalBadge, ProvisionalCallout } from '@/components/leader/DataStatus';
import { useDeferred, useOrgs, useRegions, useSource } from '@/services/hooks';
import { useDataFilter } from '@/services/dataFilter';
import { availablePeriods, campaignFor, compareScope, comparablePrevious, defaultPeriod, orgGrid, orgQuality, periodState, type Src } from '@/services/analytics';
import { orgStatus } from '@/services/campaignStats';
import { KPI_BY_CODE, deltaUnitOf, kpiDelta } from '@/lib/kpi';
import { scoreTone } from '@/lib/scoring';
import { fmtInt, fmtNum } from '@/lib/format';
import { periodShort, periodTitle } from '@/lib/periods';

const CARDS = ['users', 'visits', 'fund', 'loans', 'events', 'coverage', 'discipline', 'quality'];
const CARD_STYLE: Record<string, { icon: typeof Users; accent: Tone }> = {
  users: { icon: Users, accent: 'blue' },
  visits: { icon: DoorOpen, accent: 'violet' },
  fund: { icon: Library, accent: 'violet' },
  loans: { icon: BookOpen, accent: 'amber' },
  events: { icon: CalendarDays, accent: 'blue' },
  coverage: { icon: Target, accent: 'green' },
  discipline: { icon: Timer, accent: 'green' },
  quality: { icon: Award, accent: 'violet' },
};

export default function RegionPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const src = useSource() as unknown as Src;
  const regions = useRegions();
  const orgs = useOrgs();
  const region = regions.find((r) => r.id === id);
  const periods = useMemo(() => availablePeriods(src), [src]);
  const [period, setPeriod] = useState<PeriodKey | null>(null);
  const defP = useMemo(() => defaultPeriod(src, periods) ?? periods.at(-1)!, [src, periods]);
  const p = period ?? defP;
  const pState = useMemo(() => periodState(src, p), [src, p]);
  const isProvisional = useMemo(() => (x: PeriodKey) => !periodState(src, x).final, [src]);
  const [acceptedOnly, setAcceptedOnly] = useDataFilter();
  const list = useMemo(() => orgs.filter((o) => o.regionId === id && o.level !== 'national' && o.status === 'active').sort((a, b) => (a.level === b.level ? a.shortName.localeCompare(b.shortName, 'uz') : a.level === 'region' ? -1 : 1)), [orgs, id]);

  const data = useDeferred(() => {
    if (!region) return null;
    // taqqoslash — ikkala davrda ham ma'lumoti bor bir xil AKMlar to'plami (ikkala tomonga qo'llanadi)
    const cmp = compareScope(src, p, comparablePrevious(p), list, region.population, acceptedOnly);
    const cur = cmp.cur;
    const c = campaignFor(src, p);
    const rows = list.map((o) => {
      const q = c ? orgQuality(src, c, o.id) : null;
      const j2 = orgGrid(src, p, o.id, 'J2', acceptedOnly);
      const j3 = orgGrid(src, p, o.id, 'J3', acceptedOnly);
      const j1 = orgGrid(src, p, o.id, 'J1', acceptedOnly);
      return {
        org: o,
        score: q?.score ?? null,
        qi: q?.qi ?? null,
        status: orgStatus(q?.result ?? undefined),
        users: (j2?.['1']?.jami as number | undefined) ?? null,
        visits: (j3?.['1']?.jami as number | undefined) ?? null,
        fund: (j1?.['1']?.['jami.nusxada'] as number | undefined) ?? null,
      };
    });
    return { cur, cmp, rows };
  }, [src, p, acceptedOnly, list, region?.id]);

  if (!region) return <ErrorState title="Hudud topilmadi" />;
  if (!data.value) return <PageSkeleton />;
  const { cur, cmp, rows } = data.value;

  type Row = (typeof rows)[number];
  const cols: Column<Row>[] = [
    {
      key: 'org',
      header: 'Tashkilot',
      cell: (r) => (
        <span className="flex min-w-0 items-center gap-2.5">
          <OrgAvatar name={r.org.shortName} size="sm" />
          <span className="min-w-0">
            <span className={r.org.level === 'region' ? 'block truncate font-semibold' : 'block truncate'}>{r.org.shortName}</span>
            <span className="block truncate text-[11px] text-muted-foreground">{r.org.type}</span>
          </span>
        </span>
      ),
      sort: (r) => r.org.shortName,
      exportValue: (r) => r.org.name,
    },
    { key: 'status', header: 'Holat', cell: (r) => (r.status === 'in_review' ? <StatusBadge status="in_review" /> : <StatusBadge status={r.status} />), exportValue: (r) => r.status, hideBelow: 'md' },
    { key: 'score', header: 'Ball', align: 'right', cell: (r) => <ScoreBadge score={r.score} />, sort: (r) => r.score, exportValue: (r) => r.score ?? '' },
    { key: 'qi', header: 'Sifat indeksi', align: 'right', cell: (r) => <b className="font-semibold tabular">{fmtNum(r.qi, 1)}</b>, sort: (r) => r.qi, exportValue: (r) => r.qi ?? '', hideBelow: 'sm' },
    { key: 'users', header: 'Foydalanuvchilar', align: 'right', cell: (r) => fmtInt(r.users), sort: (r) => r.users, exportValue: (r) => r.users ?? '' },
    { key: 'visits', header: 'Tashriflar', align: 'right', cell: (r) => fmtInt(r.visits), sort: (r) => r.visits, exportValue: (r) => r.visits ?? '', hideBelow: 'md' },
    { key: 'fund', header: 'Fond (nusxa)', align: 'right', cell: (r) => fmtInt(r.fund), sort: (r) => r.fund, exportValue: (r) => r.fund ?? '', hideBelow: 'lg' },
  ];

  const scored = rows.filter((r) => r.score !== null);
  const avgScore = scored.length ? scored.reduce((a, r) => a + r.score!, 0) / scored.length : null;
  const accepted = rows.filter((r) => r.status === 'accepted').length;
  const districts = list.filter((o) => o.level === 'district').length;
  const discipline = cur.kpis.discipline;
  const tones = rows.map((r) => (r.score === null ? null : scoreTone(r.score)));
  const buckets = [
    { label: 'Yuqori ball', count: tones.filter((t) => t === 'good').length, color: 'var(--status-good)', tone: 'good' as const },
    { label: "O'rta ball", count: tones.filter((t) => t === 'mid').length, color: 'var(--status-mid)', tone: 'mid' as const },
    { label: 'Past ball', count: tones.filter((t) => t === 'bad').length, color: 'var(--status-bad)', tone: 'bad' as const },
    { label: 'Baholanmagan', count: tones.filter((t) => t === null).length, color: 'var(--status-none)', tone: 'none' as const },
  ];

  return (
    <div className="space-y-6">
      <EntityHeader
        avatarName={region.name}
        name={region.name}
        eyebrow={periodTitle(p)}
        chips={[
          { label: 'Hudud', tone: 'blue', icon: <MapPinned /> },
          { label: `${list.length} ta AKM`, tone: 'slate', icon: <Building2 /> },
        ]}
        meta={[
          { icon: <Users />, text: `Aholi: ${fmtInt(region.population)}` },
          { icon: <Building2 />, text: `${list.length - districts} viloyat, ${districts} tuman (shahar) AKM` },
        ]}
        back={
          <Button variant="outline" onClick={() => router.push('/leader/dashboard')}>
            <ArrowLeft /> Respublika
          </Button>
        }
        actions={
          <>
            <ProvisionalBadge state={pState} acceptedOnly={acceptedOnly} />
            <AcceptedToggle value={acceptedOnly} onChange={setAcceptedOnly} />
            <PeriodPicker periods={periods} value={p} onChange={setPeriod} provisional={isProvisional} />
          </>
        }
        aside={discipline !== null ? <ProgressRing value={discipline / 100} size={76} stroke={7} sub="intizom" /> : undefined}
        stats={[
          { icon: <Award />, tone: 'blue', label: "O'rtacha ball", value: fmtNum(avgScore, 1), sub: `${scored.length} ta AKM baholangan` },
          { icon: <Award />, tone: 'violet', label: 'Sifat indeksi', value: fmtNum(cur.kpis.quality, 1), sub: "hudud o'rtachasi" },
          { icon: <Timer />, tone: 'green', label: 'Hisobot intizomi', value: discipline === null ? '—' : `${fmtNum(discipline, 1)}%`, sub: "o'z vaqtida yuborilgan" },
          { icon: <CheckCircle2 />, tone: 'amber', label: 'Qabul qilingan', value: `${accepted}/${rows.length}`, sub: 'AKM hisobotlari' },
        ]}
      />
      <ProvisionalCallout state={pState} acceptedOnly={acceptedOnly} onPickFinal={period && period !== defP ? () => setPeriod(null) : undefined} />
      <div className="grid grid-cols-2 gap-3 sm:gap-4 xl:grid-cols-4">
        {CARDS.map((code) => {
          const k = KPI_BY_CODE[code];
          const v = cur.kpis[code];
          const d = kpiDelta(code, cmp.matchedCur[code], cmp.matchedPrev[code]);
          const fv = (x: number | null | undefined) => (x === null || x === undefined ? '—' : k.unit === '%' ? `${fmtNum(x, k.decimals)}%` : k.decimals ? fmtNum(x, k.decimals) : fmtInt(x));
          const scopeNote = code === 'discipline' ? 'butun qamrov bo\'yicha' : code === 'quality' ? "ikkala hisobot yuborishda baholanganlar bo'yicha" : `${cmp.matched} ta AKM bo'yicha taqqoslandi`;
          const I = CARD_STYLE[code].icon;
          const pct = code === 'discipline' || code === 'quality';
          return (
            <KpiCard
              key={code}
              className="min-w-0"
              accent={CARD_STYLE[code].accent}
              icon={<I />}
              label={k.name}
              value={v === null ? '—' : k.unit === '%' ? `${fmtNum(v, k.decimals)}%` : k.decimals ? fmtNum(v, k.decimals) : fmtInt(v)}
              delta={d.value}
              deltaUnit={deltaUnitOf(code)}
              deltaGoodWhenUp={k.higherIsBetter}
              sub={code === 'discipline' || code === 'quality' ? `${periodShort(comparablePrevious(p))} ga nisbatan` : `${cmp.matched} ta AKM bo'yicha taqqoslandi`}
              progress={pct && v !== null ? v / 100 : undefined}
              info={
                <div className="space-y-1">
                  <div className="font-semibold">{k.name}</div>
                  <div className="font-mono text-[11px]">{k.formula}</div>
                  <div className="text-muted-foreground">
                    Taqqoslash: {periodTitle(comparablePrevious(p))} → joriy: {fv(cmp.matchedPrev[code])} → {fv(cmp.matchedCur[code])}
                  </div>
                  <div className="text-muted-foreground">
                    {scopeNote}; o&apos;zgarish {d.unit === 'p.p.' ? 'foiz punktida' : d.unit === 'ball' ? 'ballda' : 'nisbiy, %'}.
                  </div>
                </div>
              }
            />
          );
        })}
      </div>
      <div className="grid gap-5 xl:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)]">
        <Section title="Hudud xaritasi" description="Nuqta — AKM joylashuvi, rangi — ball">
          <UzMap
            regions={regions}
            focusRegion={region.id}
            fill={(rid) => (rid === region.id ? 'var(--color-primary-soft)' : undefined)}
            labels={false}
            pins={rows
              .filter((r) => r.org.profile.location)
              .map((r) => ({ id: r.org.id, ...r.org.profile.location!, label: `${r.org.shortName}: ${r.score ?? '—'}`, tone: r.score === null ? 'neutral' : scoreTone(r.score) }))}
            height={380}
          />
          <div className="mt-4 flex flex-wrap gap-x-4 gap-y-1.5 border-t pt-4 text-[12px] text-muted-foreground">
            {PIN_LEGEND.map((l) => (
              <span key={l.label} className="inline-flex items-center gap-1.5">
                <span className="size-2.5 rounded-full" style={{ background: l.color }} /> {l.label}
              </span>
            ))}
          </div>
        </Section>
        <Section title="Ball taqsimoti" description={`${rows.length} ta AKM · ${periodShort(p)}`}>
          <div className="space-y-6">
            {buckets.map((b) => (
              <div key={b.label}>
                <div className="flex items-center justify-between gap-3 text-[14px]">
                  <span className="flex min-w-0 items-center gap-2">
                    <span className="size-2.5 shrink-0 rounded-[3px]" style={{ background: b.color }} />
                    <span className="truncate">{b.label}</span>
                  </span>
                  <span className="shrink-0 text-[13px] text-muted-foreground tabular">
                    <b className="font-semibold text-foreground">{b.count}</b> · {rows.length ? fmtNum((b.count / rows.length) * 100, 0) : 0}%
                  </span>
                </div>
                <Bar value={rows.length ? b.count / rows.length : 0} tone={b.tone} className="mt-2" />
              </div>
            ))}
          </div>
          <p className="mt-5 border-t pt-4 text-[12.5px] text-muted-foreground">
            Yuqori — 90 va undan ortiq, o&apos;rta — 70–89, past — 70 dan kam ball.
          </p>
        </Section>
      </div>
      <DataTable
        rows={rows}
        columns={cols}
        rowKey={(r) => r.org.id}
        rowHref={(r) => `/leader/orgs/${r.org.id}`}
        exportName={`hudud_${region.id}`}
        searchText={(r) => `${r.org.name} ${r.org.shortName}`}
        searchPlaceholder="AKM nomi bo'yicha qidirish…"
        toolbar={
          <div className="min-w-0">
            <h2 className="text-[16px] leading-6 font-semibold tracking-[-0.01em]">Hudud AKMlari</h2>
            <div className="text-[13px] text-muted-foreground">Qatorni bosing — AKM kartasi ochiladi</div>
          </div>
        }
        pageSize={25}
      />
    </div>
  );
}

const PIN_LEGEND = [
  { label: 'yuqori ball', color: 'var(--status-good)' },
  { label: "o'rta", color: 'var(--status-mid)' },
  { label: 'past', color: 'var(--status-bad)' },
  { label: 'baholanmagan', color: 'var(--status-none)' },
];
