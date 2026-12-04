'use client';

// R4. Taqqoslash (Trendora) — 2–4 ta hudud yoki davrni yonma-yon: amallar qatori (rejim, davr/hudud),
// tanlov chiplari, silliq ko'p seriyali grafik va barcha KPI bo'yicha taqqoslash jadvali.

import { useMemo, useState } from 'react';
import dynamic from 'next/dynamic';
import { Check, GitCompare, Trophy } from 'lucide-react';
import type { PeriodKey, Periodicity } from '@/types';
import { cn } from '@/lib/utils';
import { FilterTabs } from '@/components/common/FilterTabs';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { Section, PageTitle } from '@/components/common/PageHeader';
import { EmptyState } from '@/components/common/states';
import { SERIES } from '@/components/charts/chart-kit';
import { ChartSkeleton } from '@/components/charts/ChartSkeleton';
import { DataFilter, PeriodPicker } from '@/components/leader/PeriodPicker';
import { ProvisionalBadge } from '@/components/leader/DataStatus';
import { SmoothChart } from '@/components/leader/SmoothChartLazy';
import { useDeferred, useOrgs, useRegions, useSource } from '@/services/hooks';
import { useDataFilter } from '@/services/dataFilter';
import { availablePeriods, defaultPeriod, periodState, scopeKpis, type Src } from '@/services/analytics';
import { KPIS, KPI_BY_CODE } from '@/lib/kpi';
import { fmtInt, fmtNum } from '@/lib/format';
import { periodicityOf, periodShort, periodTitle } from '@/lib/periods';

// recharts og'ir — grafiklar alohida bo'lakda, sahifa chizilgandan keyin yuklanadi
const CompareBarChart = dynamic(() => import('./CompareBarChart').then((m) => m.CompareBarChart), { ssr: false, loading: () => <ChartSkeleton /> });

const KIND_LABEL: Record<Periodicity, string> = { quarter: 'Choraklar', half_year: 'Yarim yilliklar', year: 'Yillar' };

export default function ComparePage() {
  const src = useSource() as unknown as Src;
  const orgs = useOrgs();
  const regions = useRegions();
  const periods = useMemo(() => availablePeriods(src), [src]);
  const [mode, setMode] = useState<'regions' | 'periods'>('regions');
  const [period, setPeriod] = useState<PeriodKey | null>(null);
  const defP = useMemo(() => defaultPeriod(src, periods) ?? periods.at(-1)!, [src, periods]);
  const p = period ?? defP;
  const isProvisional = useMemo(() => (x: PeriodKey) => !periodState(src, x).final, [src]);
  const [acceptedOnly, setAcceptedOnly] = useDataFilter();
  const [picked, setPicked] = useState<string[]>(['nm', 'fa', 'sa']);
  const [pickedPeriods, setPickedPeriods] = useState<PeriodKey[]>([]);
  // davrlar rejimi: faqat bir davriylik (chorak ↔ chorak) — turli uzunlikdagi davrlar solishtirilmaydi
  const kinds = useMemo(() => [...new Set(periods.map(periodicityOf))] as Periodicity[], [periods]);
  const [kindSel, setKind] = useState<Periodicity>('quarter');
  const kind = kinds.includes(kindSel) ? kindSel : kinds[0];
  const kindPeriods = periods.filter((x) => periodicityOf(x) === kind);
  const [region, setRegion] = useState('all');
  const [chartKpi, setChartKpi] = useState('users');
  const [view, setView] = useState<'trend' | 'bars'>('trend');
  const monitored = useMemo(() => orgs.filter((o) => o.level !== 'national' && o.status === 'active'), [orgs]);
  const qPeriods = periods.filter((x) => x.includes('Q'));
  const selPeriods = (pickedPeriods.length ? pickedPeriods : kindPeriods.slice(-3)).filter((x) => periodicityOf(x) === kind);

  const data = useDeferred(() => {
    if (mode === 'regions') {
      return picked.map((rid) => {
        const r = regions.find((x) => x.id === rid)!;
        return { label: r.shortName, kpis: scopeKpis(src, p, monitored.filter((o) => o.regionId === rid), r.population, acceptedOnly).kpis };
      });
    }
    const scopeOrgs = region === 'all' ? monitored : monitored.filter((o) => o.regionId === region);
    const pop = region === 'all' ? regions.reduce((a, r) => a + r.population, 0) : regions.find((r) => r.id === region)!.population;
    return [...selPeriods]
      .sort((a, b) => periods.indexOf(a) - periods.indexOf(b))
      .map((per) => ({ label: `${periodShort(per)}${isProvisional(per) ? '*' : ''}`, kpis: scopeKpis(src, per, scopeOrgs, pop, acceptedOnly).kpis }));
  }, [src, mode, picked, p, selPeriods.join(','), region, monitored, acceptedOnly]);

  // hududlar rejimi: tanlangan hududlarning choraklar bo'yicha dinamikasi (silliq grafik uchun)
  const trend = useDeferred(() => {
    if (mode !== 'regions') return null;
    return qPeriods.map((q) => ({
      period: periodShort(q),
      kpis: Object.fromEntries(
        picked.map((rid) => {
          const r = regions.find((x) => x.id === rid)!;
          return [rid, scopeKpis(src, q, monitored.filter((o) => o.regionId === rid), r.population, acceptedOnly).kpis];
        }),
      ),
    }));
  }, [src, mode, picked, qPeriods.join(','), monitored, regions, acceptedOnly]);

  const toggle = <T,>(list: T[], v: T, set: (x: T[]) => void) => set(list.includes(v) ? list.filter((x) => x !== v) : list.length >= 4 ? list : [...list, v]);
  const shown = KPIS.filter((k) => !['subscriptions'].includes(k.code));
  const fmt = (code: string, v: number | null) => (v === null ? '—' : KPI_BY_CODE[code].unit === '%' ? `${fmtNum(v, KPI_BY_CODE[code].decimals)}%` : KPI_BY_CODE[code].decimals ? fmtNum(v, KPI_BY_CODE[code].decimals) : fmtInt(v));

  const sortedSel = [...selPeriods].sort((a, b) => periods.indexOf(a) - periods.indexOf(b));
  const count = mode === 'regions' ? picked.length : selPeriods.length;
  const colorOf = (i: number) => (i >= 0 ? SERIES[i] : undefined);
  const k = KPI_BY_CODE[chartKpi];
  const showTrend = mode === 'regions' && view === 'trend';
  const trendSeries = picked.map((rid, i) => ({ key: rid, name: regions.find((r) => r.id === rid)?.shortName ?? rid, color: SERIES[i], area: i === 0 }));
  const trendData = (trend.value ?? []).map((row) => ({ period: row.period, ...Object.fromEntries(picked.map((rid) => [rid, row.kpis[rid]?.[chartKpi] ?? null])) }));
  const scopeTitle = mode === 'regions' ? periodTitle(p) : region === 'all' ? 'Respublika' : regions.find((r) => r.id === region)?.name;

  return (
    <div className="space-y-6">
      <PageTitle>Taqqoslash</PageTitle>
      {/* ── amallar qatori ── */}
      <div className="flex flex-wrap items-center gap-2.5">
        <FilterTabs
          value={mode}
          onValueChange={setMode}
          label="Taqqoslash turi"
          options={[
            { value: 'regions', label: 'Hududlar' },
            { value: 'periods', label: 'Davrlar' },
          ]}
        />
        {mode === 'regions' ? (
          <>
            <PeriodPicker periods={periods} value={p} onChange={setPeriod} provisional={isProvisional} />
            <ProvisionalBadge state={periodState(src, p)} acceptedOnly={acceptedOnly} />
          </>
        ) : (
          <>
            <Select
              value={kind}
              onValueChange={(v) => {
                setKind(v as Periodicity);
                setPickedPeriods([]);
              }}
            >
              <SelectTrigger className="w-44" aria-label="Davriylik">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {kinds.map((k) => (
                  <SelectItem key={k} value={k}>
                    {KIND_LABEL[k]}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
            <Select value={region} onValueChange={setRegion}>
              <SelectTrigger className="w-52" aria-label="Hudud">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="all">Respublika</SelectItem>
                {regions.map((r) => (
                  <SelectItem key={r.id} value={r.id}>
                    {r.shortName}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </>
        )}
        <DataFilter acceptedOnly={acceptedOnly} onAcceptedOnly={setAcceptedOnly} />
        <span
          className={cn(
            'ml-auto inline-flex h-[22px] items-center gap-1.5 rounded-full px-2 text-[12px] font-medium tabular',
            count >= 2 ? 'bg-[var(--tone-green-bg)] text-[var(--tone-green-fg)]' : 'bg-[var(--tone-amber-bg)] text-[var(--tone-amber-fg)]',
          )}
        >
          <span className={cn('size-1.5 rounded-full', count >= 2 ? 'bg-[var(--status-good)]' : 'bg-[var(--status-mid)]')} />
          {count}/4 tanlandi
        </span>
      </div>

      {/* ── tanlov ── */}
      <Section
        title={mode === 'regions' ? 'Hududlarni tanlang' : 'Davrlarni tanlang'}
        description={
          mode === 'regions'
            ? "Kamida 2 ta, ko'pi bilan 4 ta — har biriga grafik rangi biriktiriladi"
            : `Kamida 2 ta, ko'pi bilan 4 ta — faqat bir xil davriylik (${KIND_LABEL[kind].toLowerCase()}). * — dastlabki ma'lumot (hisobot yuborish yopilmagan)`
        }
        actions={
          (mode === 'regions' ? picked.length : pickedPeriods.length) > 0 ? (
            <button type="button" onClick={() => (mode === 'regions' ? setPicked([]) : setPickedPeriods([]))} className="text-[13px] font-medium text-[var(--color-primary-hex)] hover:underline">
              Tozalash
            </button>
          ) : undefined
        }
      >
        {mode === 'regions' ? (
          <div className="flex flex-wrap gap-2">
            {regions.map((r) => {
              const i = picked.indexOf(r.id);
              return <Chip key={r.id} label={r.shortName} active={i >= 0} color={colorOf(i)} disabled={i < 0 && picked.length >= 4} onClick={() => toggle(picked, r.id, setPicked)} />;
            })}
          </div>
        ) : (
          <div className="flex flex-wrap gap-2">
            {kindPeriods.map((x) => {
              const i = sortedSel.indexOf(x);
              return <Chip key={x} label={`${periodShort(x)}${isProvisional(x) ? '*' : ''}`} active={i >= 0} color={colorOf(i)} disabled={i < 0 && selPeriods.length >= 4} onClick={() => toggle(selPeriods, x, setPickedPeriods)} />;
            })}
          </div>
        )}
      </Section>

      {count < 2 ? (
        <EmptyState icon={<GitCompare />} title="Kamida 2 ta tanlang" description="Taqqoslash uchun yuqoridagi ro'yxatdan kamida ikkita hudud yoki davrni belgilang." />
      ) : !data.value ? (
        <div className="skeleton-shimmer h-96 rounded-2xl" />
      ) : (
        <>
          {/* ── grafik ── */}
          <Section
            title={k.name}
            description={showTrend ? `${k.unit} · choraklar bo'yicha dinamika` : `${k.unit} · ${scopeTitle}`}
            actions={
              <>
                {mode === 'regions' && (
                  <FilterTabs
                    value={view}
                    onValueChange={setView}
                    label="Grafik ko'rinishi"
                    options={[
                      { value: 'trend', label: 'Dinamika' },
                      { value: 'bars', label: 'Davr' },
                    ]}
                  />
                )}
                <Select value={chartKpi} onValueChange={setChartKpi}>
                  <SelectTrigger size="sm" className="w-44 sm:w-56" aria-label="Grafik ko'rsatkichi">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {shown.map((x) => (
                      <SelectItem key={x.code} value={x.code}>
                        {x.name}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </>
            }
          >
            <div className="mb-4 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
              <div className="flex flex-wrap gap-x-5 gap-y-2">
                {data.value.map((d, i) => (
                  <div key={d.label} className="min-w-0">
                    <div className="flex items-center gap-1.5 text-[12.5px] text-muted-foreground">
                      <span className="size-2.5 rounded-[3px]" style={{ background: SERIES[i] }} />
                      {d.label}
                    </div>
                    <div className="mt-0.5 text-[20px] leading-tight font-semibold tracking-[-0.02em] tabular">{fmt(chartKpi, d.kpis[chartKpi])}</div>
                  </div>
                ))}
              </div>
            </div>
            {showTrend ? (
              trend.value ? (
                <SmoothChart data={trendData} xKey="period" series={trendSeries} height={300} format={(v) => fmt(chartKpi, v)} highlight={trendData.at(-1)?.period ?? null} />
              ) : (
                <div className="skeleton-shimmer h-[300px] rounded-xl" />
              )
            ) : (
              <div className="h-[300px]">
                <CompareBarChart bars={data.value.map((d) => ({ name: d.label, value: d.kpis[chartKpi] }))} name={k.name} format={(v) => fmt(chartKpi, v)} />
              </div>
            )}
          </Section>

          {/* ── jadval ── */}
          <Section title={`Barcha ko'rsatkichlar · ${scopeTitle}`} description="Qatorni bosing — grafik shu ko'rsatkichga o'tadi. Eng yaxshi qiymat yashil bilan belgilangan." bodyClassName="p-0">
            <div className="overflow-x-auto px-4 pt-4 pb-2">
              <table className="w-full border-separate border-spacing-0 text-[14px]">
                <thead>
                  <tr className="[&>th]:h-10 [&>th]:border-y [&>th]:bg-secondary [&>th]:px-3.5 [&>th]:text-[13px] [&>th]:font-medium [&>th]:whitespace-nowrap [&>th]:text-muted-foreground [&>th:first-child]:rounded-l-[10px] [&>th:first-child]:border-l [&>th:last-child]:rounded-r-[10px] [&>th:last-child]:border-r">
                    <th className="text-left">Ko&apos;rsatkich</th>
                    {data.value.map((d, i) => (
                      <th key={d.label} className="text-right">
                        <span className="inline-flex items-center gap-1.5">
                          <span className="size-2.5 rounded-[3px]" style={{ background: SERIES[i] }} />
                          <span className="text-foreground">{d.label}</span>
                        </span>
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {shown.map((kk) => {
                    const vals = data.value!.map((d) => d.kpis[kk.code]);
                    const nums = vals.filter((v): v is number => v !== null);
                    const best = nums.length ? (kk.higherIsBetter ? Math.max(...nums) : Math.min(...nums)) : null;
                    const active = chartKpi === kk.code;
                    return (
                      <tr
                        key={kk.code}
                        className={cn('cursor-pointer transition-colors [&>td]:border-b [&>td]:px-3.5 [&>td]:py-3 [&:last-child>td]:border-b-0', active ? '[&>td]:bg-[var(--color-primary-soft)]' : 'hover:[&>td]:bg-secondary/60')}
                        onClick={() => setChartKpi(kk.code)}
                        aria-selected={active}
                      >
                        <td className={cn('relative min-w-48', active && 'font-medium')}>
                          {active && <span className="absolute inset-y-2 left-0 w-[3px] rounded-r bg-[var(--brand)]" />}
                          {kk.name} <span className="text-[12px] text-[var(--color-text-faint)]">{kk.unit}</span>
                        </td>
                        {vals.map((v, i) => {
                          const isBest = v !== null && v === best && nums.length > 1;
                          return (
                            <td key={i} className="text-right whitespace-nowrap tabular">
                              {isBest ? (
                                <span className="inline-flex h-[22px] items-center gap-1 rounded-full border border-[color-mix(in_oklab,var(--tone-green-fg),transparent_72%)] bg-[var(--tone-green-bg)] px-2 text-[13px] font-semibold text-[var(--tone-green-fg)]">
                                  <Trophy className="size-3" />
                                  {fmt(kk.code, v)}
                                </span>
                              ) : (
                                fmt(kk.code, v)
                              )}
                            </td>
                          );
                        })}
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </Section>
        </>
      )}
    </div>
  );
}

function Chip({ label, active, color, disabled, onClick }: { label: string; active: boolean; color?: string; disabled?: boolean; onClick: () => void }) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      aria-pressed={active}
      className={cn(
        'inline-flex h-9 items-center gap-2 rounded-[10px] border px-3 text-[13px] font-medium transition-colors',
        active ? 'border-input bg-card text-foreground shadow-[var(--shadow-xs)]' : 'border-transparent bg-secondary text-muted-foreground hover:text-foreground',
        disabled && 'cursor-not-allowed opacity-45 hover:text-muted-foreground',
      )}
    >
      {active ? (
        <span className="flex size-4 items-center justify-center rounded-[4px] text-white" style={{ background: color }}>
          <Check className="size-3" strokeWidth={3} />
        </span>
      ) : (
        <span className="size-4 rounded-[4px] border border-input bg-card" />
      )}
      {label}
    </button>
  );
}
