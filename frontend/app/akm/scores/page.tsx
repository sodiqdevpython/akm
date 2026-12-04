'use client';

// "Ballarim" (Trendora "Analytics Overview"): KPI kartalar, ball / o'rin dinamikasi grafigi,
// joriy davr shkalasi va shakllar segmentlari, davrlar bo'yicha tafsilot jadvali (ochiladigan qatorlar).

import { Fragment, useEffect, useMemo, useState } from 'react';
import Link from 'next/link';
import dynamic from 'next/dynamic';
import { ArrowDown, ArrowUp, Award, ChevronDown, ChevronRight, ClipboardList, ListTree, Medal, Minus, TimerOff, Trophy } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { PageHeader, Section } from '@/components/common/PageHeader';
import { KpiCard } from '@/components/common/KpiCard';
import { EmptyState, PageSkeleton } from '@/components/common/states';
import { ScoreBadge, SeverityIcon, StatusBadge, TONE } from '@/components/common/badges';
import { Legend } from '@/components/charts/chart-kit';
import { ChartSkeleton } from '@/components/charts/ChartSkeleton';
import { ScoreGauge } from '@/components/validation/ScoreGauge';
import { useCampaigns, useCurrentOrg, useOrgActiveCampaign, useOrgs, useRegionResults, useRegions, useSource } from '@/services/hooks';
import { isServerMode } from '@/services/sync';
import { rankOf } from '@/services/regionResults';
import { evaluate, orgCampaignResult, type OrgCampaignResult } from '@/services/evaluation';
import { periodShort, periodTitle, comparePeriods } from '@/lib/periods';
import { fmtNum } from '@/lib/format';
import { scoreTone } from '@/lib/scoring';
import { cn } from '@/lib/utils';
import type { Campaign } from '@/types';

interface Point {
  campaign: Campaign;
  result: OrgCampaignResult | null;
  rank: { pos: number; of: number } | null;
  /** hudud AKMlarining o'rtacha bali */
  regionAvg: number | null;
}

type Metric = 'score' | 'rank';

// recharts og'ir — grafik alohida bo'lakda, sahifa chizilgandan keyin yuklanadi
const ScoresChart = dynamic(() => import('./ScoresChart').then((m) => m.ScoresChart), { ssr: false, loading: () => <ChartSkeleton /> });

const SCORE_BAR = { good: 'bg-[var(--series-4)]', mid: 'bg-[var(--series-3)]', bad: 'bg-[var(--color-error)]' } as const;

/** Davr turi: chorak / yarim yillik / yillik — faqat bir xil turdagi davrlar solishtiriladi */
function periodKind(p: string): string {
  return p.includes('Q') ? 'Q' : p.includes('H') ? 'H' : 'Y';
}

export default function ScoresPage() {
  const org = useCurrentOrg();
  const src = useSource();
  const active = useOrgActiveCampaign(org?.id);
  const campaigns = useCampaigns();
  const orgs = useOrgs();
  const regions = useRegions();
  const [points, setPoints] = useState<Point[] | null>(null);
  const [open, setOpen] = useState<string | null>(null);
  const [metric, setMetric] = useState<Metric>('score');

  const mine = useMemo(() => (org ? campaigns.filter((c) => src.orgSubmissions(c.id, org.id).length).sort((a, b) => comparePeriods(a.period, b.period)) : []), [campaigns, src, org]);

  // server rejimida boshqa tashkilotlar hisobotlari brauzerda yo'q — o'rin va hudud o'rtachasi serverdan
  const server = isServerMode();
  const remote = useRegionResults(
    mine.map((c) => c.id),
    server,
  );

  useEffect(() => {
    if (!org) return;
    if (server && mine.length && !remote.ready) return;
    const regionIds = server ? [] : orgs.filter((o) => o.regionId === org.regionId && o.level !== 'national' && o.status === 'active').map((o) => o.id);
    // hudud reytingi uchun ~13 × 7 hisob — UI bloklanmasligi uchun keyingi tick'da
    const t = setTimeout(() => {
      setPoints(
        mine.map((c) => {
          const result = orgCampaignResult(src, c.id, org.id);
          if (server) {
            const r = remote.results.get(c.id);
            return { campaign: c, result, rank: rankOf(r, org.id), regionAvg: r?.avg ?? null };
          }
          const all = regionIds.map((id) => orgCampaignResult(src, c.id, id)).filter((r): r is OrgCampaignResult => Boolean(r?.score));
          all.sort((a, b) => b.score!.total - a.score!.total);
          const i = all.findIndex((r) => r.orgId === org.id);
          const regionAvg = all.length ? all.reduce((a, r) => a + r.score!.total, 0) / all.length : null;
          return { campaign: c, result, rank: i >= 0 ? { pos: i + 1, of: all.length } : null, regionAvg };
        }),
      );
    }, 30);
    return () => clearTimeout(t);
  }, [org, mine, orgs, src, server, remote]);

  if (!org || !points) return <PageSkeleton rows={2} />;
  if (!points.length) return <EmptyState title="Hali ball yo'q" description="Birinchi hisobot yuborilgandan so'ng ball dinamikasi shu yerda ko'rinadi." icon={<Award />} />;

  const scored = points.filter((p) => p.result?.score);
  // joriy davr — tashkilotning faol e'loni (AKM bosh sahifasidagi kabi); bo'lmasa oxirgi baholangan davr
  const cur = (active && points.find((p) => p.campaign.id === active.id)) || (scored.at(-1) ?? null);
  // solishtirish faqat bir xil turdagi (chorak ↔ chorak, yarim yillik ↔ yarim yillik) oldingi davr bilan
  const curIdx = cur ? points.indexOf(cur) : -1;
  const prev = cur ? (points.slice(0, curIdx).filter((p) => p.result?.score && periodKind(p.campaign.period) === periodKind(cur.campaign.period)).at(-1) ?? null) : null;
  const curScore = cur?.result?.score?.total ?? null;
  // o'zgarish bitta birlikda — ball (KPI va grafik sarlavhasi bir xil)
  const delta = curScore !== null && prev ? curScore - prev.result!.score!.total : null;
  const rankDelta = cur?.rank && prev?.rank ? prev.rank.pos - cur.rank.pos : null;
  const avg = scored.length ? scored.reduce((a, p) => a + p.result!.score!.total, 0) / scored.length : null;
  const best = scored.reduce<Point | null>((b, p) => (!b || p.result!.score!.total > b.result!.score!.total ? p : b), null);
  const penalties = cur?.result?.score ? cur.result.score.latePenalty + cur.result.score.returnPenalty : 0;
  const region = regions.find((r) => r.id === org.regionId);
  const totalWeight = cur?.result?.parts.reduce((a, p) => a + p.weight, 0) ?? 0;

  // grafik ma'lumotlari: joriy davr ustuni ajratib ko'rsatiladi
  const scoreVals = points.flatMap((p) => [p.result?.score?.total, p.regionAvg]).filter((v): v is number => typeof v === 'number');
  const lo = scoreVals.length ? Math.max(0, Math.floor((Math.min(...scoreVals) - 5) / 10) * 10) : 50;
  const maxRank = Math.max(1, ...points.map((p) => p.rank?.of ?? 1));
  const chart = points.map((p) => ({
    period: periodShort(p.campaign.period),
    score: p.result?.score?.total ?? null,
    region: p.regionAvg !== null ? Math.round(p.regionAvg * 10) / 10 : null,
    rank: p.rank?.pos ?? null,
    hl: p.campaign.id === cur?.campaign.id ? (metric === 'score' ? [lo, 100] : [1, maxRank]) : null,
  }));

  const showDetails = (id: string) => {
    setOpen(id);
    requestAnimationFrame(() => document.getElementById('details')?.scrollIntoView({ behavior: 'smooth', block: 'start' }));
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title={cur ? `${periodTitle(cur.campaign.period)} natijasi` : 'Ball hali hisoblanmagan'}
        description={
          cur ? (
            <>
              {cur.campaign.title}.{' '}
              {delta !== null &&
                prev &&
                (Math.abs(delta) < 0.05
                  ? `${periodShort(prev.campaign.period)} bilan bir xil.`
                  : delta > 0
                    ? `${periodShort(prev.campaign.period)} ga nisbatan +${fmtNum(delta, 1)} ball — yaxshi natija!`
                    : `${periodShort(prev.campaign.period)} ga nisbatan ${fmtNum(delta, 1)} ball — ayirmalarni ko'rib chiqing.`)}
            </>
          ) : (
            "Birinchi yuborilgan hisobotdan so'ng ball shu yerda ko'rinadi."
          )
        }
        actions={
          <>
            <Button asChild variant="outline">
              <Link href="/akm/reports">
                <ClipboardList /> Hisobotlarim
              </Link>
            </Button>
            {cur && (
              <Button onClick={() => showDetails(cur.campaign.id)}>
                <ListTree /> Ayirmalarni ko&apos;rish
              </Button>
            )}
          </>
        }
      />

      <div className="grid grid-cols-2 gap-3 sm:gap-4 xl:grid-cols-4">
        <KpiCard
          label="Joriy ball"
          value={curScore !== null ? fmtNum(curScore, curScore % 1 ? 1 : 0) : '—'}
          sub={
            delta !== null && prev ? (
              <span className="inline-flex flex-wrap items-center gap-1.5">
                <DeltaPill value={delta} suffix=" ball" />
                {periodShort(prev.campaign.period)} ga nisbatan
              </span>
            ) : (
              "shu turdagi oldingi davr yo'q"
            )
          }
          icon={<Award />}
        />
        <KpiCard
          label="Hududdagi o'rin"
          value={cur?.rank ? `${cur.rank.pos}/${cur.rank.of}` : '—'}
          sub={
            rankDelta === null ? (
              (region?.name ?? 'hudud reytingi')
            ) : rankDelta === 0 ? (
              "o'rin o'zgarmadi"
            ) : (
              <span className={cn('inline-flex items-center gap-1', rankDelta > 0 ? 'text-[var(--tone-green-fg)]' : 'text-[var(--tone-rose-fg)]')}>
                {rankDelta > 0 ? <ArrowUp className="size-3.5" /> : <ArrowDown className="size-3.5" />}
                {Math.abs(rankDelta)} pog&apos;ona {rankDelta > 0 ? 'yuqoriladi' : 'pastladi'}
              </span>
            )
          }
          icon={<Trophy />}
        />
        <KpiCard
          label="O'rtacha ball"
          value={avg === null ? '—' : fmtNum(avg, 1)}
          sub={best ? `eng yuqori: ${fmtNum(best.result!.score!.total, 1)} (${periodShort(best.campaign.period)})` : undefined}
          icon={<Medal />}
        />
        <KpiCard
          label="Jarimalar"
          value={penalties ? `−${fmtNum(penalties, 0)}` : '0'}
          sub={penalties ? 'kechikish va qaytarilganlik' : "joriy davrda jarima yo'q"}
          icon={<TimerOff />}
          tone={penalties ? 'warn' : undefined}
        />
      </div>

      <div className="grid gap-5 xl:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
        <Section
          title={metric === 'score' ? 'Ball dinamikasi' : "Hududdagi o'rin dinamikasi"}
          className="flex flex-col"
          bodyClassName="flex flex-1 flex-col p-0"
          actions={
            <Select value={metric} onValueChange={(v) => setMetric(v as Metric)}>
              <SelectTrigger size="sm" className="w-[150px]" aria-label="Ko'rsatkich">
                <SelectValue />
              </SelectTrigger>
              <SelectContent position="popper" align="end">
                <SelectItem value="score">Ball</SelectItem>
                <SelectItem value="rank">Hududdagi o&apos;rin</SelectItem>
              </SelectContent>
            </Select>
          }
        >
          <div className="flex flex-1 flex-col px-5 pt-4 pb-3">
            <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
              <div className="flex min-w-0 flex-wrap items-center gap-2">
                {metric === 'score' ? (
                  <>
                    <span className="text-[28px] leading-none font-semibold tracking-[-0.02em] tabular">{curScore !== null ? fmtNum(curScore, 1) : '—'}</span>
                    {delta !== null && <DeltaPill value={delta} suffix=" ball" />}
                    <span className="text-[13px] text-muted-foreground">{prev ? `${periodShort(prev.campaign.period)} ga nisbatan` : 'joriy davr'}</span>
                  </>
                ) : (
                  <>
                    <span className="text-[28px] leading-none font-semibold tracking-[-0.02em] tabular">{cur?.rank ? `${cur.rank.pos}-o'rin` : '—'}</span>
                    <span className="text-[13px] text-muted-foreground">{cur?.rank ? `${cur.rank.of} ta AKM orasida · kichik raqam — yaxshi` : ''}</span>
                  </>
                )}
              </div>
              <Legend
                items={
                  metric === 'score'
                    ? [
                        { label: 'Mening balim', color: 'var(--series-1)' },
                        { label: 'Hudud o\'rtachasi', color: 'var(--series-3)' },
                      ]
                    : [{ label: "O'rin", color: 'var(--series-2)' }]
                }
              />
            </div>
            <div className="mt-4 h-[280px] min-w-0 xl:h-auto xl:min-h-[280px] xl:flex-1">
              <ScoresChart chart={chart} metric={metric} lo={lo} maxRank={maxRank} />
            </div>
          </div>
        </Section>

        {/* joriy davr: shkala + shakllar segmentlari */}
        <Section title="Joriy davr" description={cur ? periodTitle(cur.campaign.period) : undefined}>
          {cur?.result?.score ? (
            <div className="space-y-5">
              <div className="flex flex-col items-center">
                <ScoreGauge score={curScore} size={200} label="Yakuniy ball (100 dan)" />
              </div>
              <dl className="grid grid-cols-3 divide-x rounded-xl border bg-[var(--color-subtle)] text-center">
                <div className="px-2 py-2.5">
                  <dt className="mono-label">Vaznli</dt>
                  <dd className="mt-0.5 text-[15px] font-semibold tabular">{fmtNum(cur.result.score.weighted, 1)}</dd>
                </div>
                <div className="px-2 py-2.5">
                  <dt className="mono-label">Kechikish</dt>
                  <dd className={cn('mt-0.5 text-[15px] font-semibold tabular', cur.result.score.latePenalty > 0 && 'text-[var(--tone-rose-fg)]')}>{cur.result.score.latePenalty ? `−${cur.result.score.latePenalty}` : '0'}</dd>
                </div>
                <div className="px-2 py-2.5">
                  <dt className="mono-label">Qaytarish</dt>
                  <dd className={cn('mt-0.5 text-[15px] font-semibold tabular', cur.result.score.returnPenalty > 0 && 'text-[var(--tone-rose-fg)]')}>{cur.result.score.returnPenalty ? `−${cur.result.score.returnPenalty}` : '0'}</dd>
                </div>
              </dl>
              <ul className="space-y-3.5">
                {[...cur.result.parts].sort((a, b) => a.code.localeCompare(b.code, 'uz', { numeric: true })).map((p) => (
                  <li key={p.subId}>
                    <Link href={`/akm/reports/${p.subId}`} className="group block">
                      <span className="flex items-center justify-between gap-3 text-[14px]">
                        <span className="flex min-w-0 items-center gap-2">
                          <span className="font-medium tabular">{p.code}</span>
                          <span className="truncate text-[12.5px] text-muted-foreground group-hover:text-foreground">vazn {fmtNum(totalWeight ? (p.weight / totalWeight) * 100 : 0, 0)}%</span>
                        </span>
                        <span className="shrink-0 text-[13px] text-muted-foreground tabular">{p.score === null ? '—' : fmtNum(p.score, p.score % 1 ? 1 : 0)}</span>
                      </span>
                      <span className="mt-2 block h-2 overflow-hidden rounded-full bg-[var(--chart-grid)]">
                        <span className={cn('block h-full rounded-full', SCORE_BAR[scoreTone(p.score)])} style={{ width: `${Math.max(0, Math.min(100, p.score ?? 0))}%` }} />
                      </span>
                    </Link>
                  </li>
                ))}
              </ul>
            </div>
          ) : (
            <EmptyState title="Ball hali hisoblanmagan" description="Joriy davr hisobotlari yuborilgach shu yerda ko'rinadi." icon={<Award />} className="border-0" />
          )}
        </Section>
      </div>

      <div id="details" className="scroll-mt-20">
        <Section title="Davrlar bo'yicha tafsilot" description="Qatorni bosing — shakllar bo'yicha ball va ayirmalar ochiladi" bodyClassName="px-3 pt-4 pb-3 sm:px-5">
          <div className="overflow-x-auto">
            <table className="w-full border-separate border-spacing-0 text-[14px]">
              <thead className="text-[13px] text-muted-foreground">
                <tr>
                  <th className="w-9 rounded-l-[10px] border-y border-l bg-secondary">
                    <span className="sr-only">Tafsilot</span>
                  </th>
                  <th className="border-y bg-secondary px-3 py-2.5 text-left font-medium">Davr</th>
                  <th className="hidden border-y bg-secondary px-3 py-2.5 text-left font-medium md:table-cell">Hisobot yuborish</th>
                  <th className="hidden border-y bg-secondary px-3 py-2.5 text-right font-medium sm:table-cell">Vaznli</th>
                  <th className="hidden border-y bg-secondary px-3 py-2.5 text-right font-medium sm:table-cell">Kechikish</th>
                  <th className="hidden border-y bg-secondary px-3 py-2.5 text-right font-medium sm:table-cell">Qaytarish</th>
                  <th className="border-y bg-secondary px-3 py-2.5 text-right font-medium">Yakuniy</th>
                  <th className="rounded-r-[10px] border-y border-r bg-secondary px-3 py-2.5 text-right font-medium">O&apos;rin</th>
                </tr>
              </thead>
              <tbody>
                {[...points].reverse().map((p) => {
                  const isOpen = open === p.campaign.id;
                  return (
                    <Fragment key={p.campaign.id}>
                      <tr
                        className={cn('cursor-pointer transition-colors hover:bg-[var(--color-subtle)] [&>td]:border-b', isOpen && 'bg-[var(--color-subtle)]')}
                        onClick={(e) => {
                          // tugmaning o'zi bosilganda ikki marta almashmasligi uchun
                          if ((e.target as HTMLElement).closest('button')) return;
                          setOpen(isOpen ? null : p.campaign.id);
                        }}
                      >
                        <td className="pl-1.5 text-muted-foreground">
                          <button
                            type="button"
                            aria-expanded={isOpen}
                            aria-controls={isOpen && p.result ? `score-detail-${p.campaign.id}` : undefined}
                            aria-label={`${periodTitle(p.campaign.period)} — ball tafsiloti`}
                            onClick={() => setOpen(isOpen ? null : p.campaign.id)}
                            className="flex size-7 items-center justify-center rounded-md transition-colors outline-none hover:bg-secondary hover:text-foreground focus-visible:ring-3 focus-visible:ring-ring/50"
                          >
                            {isOpen ? <ChevronDown className="size-4" /> : <ChevronRight className="size-4" />}
                          </button>
                        </td>
                        <td className="px-3 py-3">
                          <div className="font-medium">{periodTitle(p.campaign.period)}</div>
                          <div className="text-[12px] text-muted-foreground md:hidden">{p.campaign.title}</div>
                        </td>
                        <td className="hidden px-3 py-3 text-muted-foreground md:table-cell">{p.campaign.title}</td>
                        <td className="hidden px-3 py-3 text-right tabular sm:table-cell">{p.result?.score ? fmtNum(p.result.score.weighted, 1) : '—'}</td>
                        <td className="hidden px-3 py-3 text-right text-[var(--tone-rose-fg)] tabular sm:table-cell">{p.result?.score?.latePenalty ? `−${p.result.score.latePenalty}` : <span className="text-muted-foreground">—</span>}</td>
                        <td className="hidden px-3 py-3 text-right text-[var(--tone-rose-fg)] tabular sm:table-cell">{p.result?.score?.returnPenalty ? `−${p.result.score.returnPenalty}` : <span className="text-muted-foreground">—</span>}</td>
                        <td className="px-3 py-3 text-right">
                          <ScoreBadge score={p.result?.score?.total ?? null} />
                        </td>
                        <td className="px-3 py-3 text-right">
                          {p.rank ? (
                            <span className={cn('inline-flex h-[22px] items-center rounded-full px-2 text-[12px] font-medium tabular', p.rank.pos <= 3 ? TONE.violet : TONE.slate)}>
                              {p.rank.pos}/{p.rank.of}
                            </span>
                          ) : (
                            <span className="text-[12px] text-muted-foreground">—</span>
                          )}
                        </td>
                      </tr>
                      {isOpen && p.result && (
                        <tr id={`score-detail-${p.campaign.id}`} className="bg-[var(--color-subtle)]">
                          <td colSpan={8} className="border-b px-3 pt-1 pb-4 sm:pl-11">
                            <Breakdown result={p.result} />
                          </td>
                        </tr>
                      )}
                    </Fragment>
                  );
                })}
              </tbody>
            </table>
          </div>
        </Section>
      </div>
    </div>
  );
}

function DeltaPill({ value, suffix = '' }: { value: number; suffix?: string }) {
  const flat = Math.abs(value) < 0.05;
  return (
    <span
      className={cn(
        'inline-flex h-[22px] items-center gap-1 rounded-full border px-1.5 text-[12px] font-semibold tabular',
        flat ? 'border-input bg-card text-muted-foreground' : value > 0 ? 'border-[color-mix(in_oklab,var(--tone-green-fg),transparent_75%)] bg-[var(--tone-green-bg)] text-[var(--tone-green-fg)]' : 'border-[color-mix(in_oklab,var(--tone-rose-fg),transparent_75%)] bg-[var(--tone-rose-bg)] text-[var(--tone-rose-fg)]',
      )}
    >
      {flat ? <Minus className="size-3" /> : value > 0 ? <ArrowUp className="size-3" strokeWidth={2.5} /> : <ArrowDown className="size-3" strokeWidth={2.5} />}
      {fmtNum(Math.abs(value), 1)}
      {suffix}
    </span>
  );
}

function Breakdown({ result }: { result: OrgCampaignResult }) {
  const src = useSource();
  return (
    <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
      {result.parts.map((p) => {
        const ev = p.status === 'not_started' || p.status === 'missed' ? null : evaluate(src, p.subId);
        return (
          <Link key={p.subId} href={`/akm/reports/${p.subId}`} className="card-interactive min-w-0 rounded-xl border bg-card p-3.5 text-[12.5px]">
            <div className="mb-2.5 flex items-center gap-2">
              <span className="flex size-8 shrink-0 items-center justify-center rounded-full bg-secondary text-[11.5px] font-semibold tabular">{p.code}</span>
              <StatusBadge status={p.status} />
              <ScoreBadge score={p.score} className="ml-auto" />
            </div>
            {ev?.score.deductions.length ? (
              <ul className="space-y-1.5">
                {ev.score.deductions.slice(0, 4).map((d) => (
                  <li key={d.ruleId} className="flex items-start gap-1.5">
                    <SeverityIcon severity={d.severity} className="mt-0.5" />
                    <span className="min-w-0 flex-1 truncate" title={d.message}>
                      {d.message}
                    </span>
                    <span className="text-[var(--tone-rose-fg)] tabular">−{d.capped}</span>
                  </li>
                ))}
                {ev.score.deductions.length > 4 && <li className="text-muted-foreground">yana {ev.score.deductions.length - 4} ta ayirma…</li>}
              </ul>
            ) : (
              <div className="text-muted-foreground">{ev ? "Ayirmalar yo'q — a'lo" : '—'}</div>
            )}
          </Link>
        );
      })}
    </div>
  );
}
