'use client';

// B9. Statistika (Trendora "Analytics Overview"): davr → shakl → ko'rsatkich (qator) → ustun → kesim → davr(lar).
// Amallar qatori, KPI kartalari, grafik + ulushlar kesimi, kesim jadvali (drill-down) va yig'ma jadval.

import { useMemo, useState } from 'react';
import dynamic from 'next/dynamic';
import { ChevronRight, Download, FileCheck2, Globe2, Hash, MapPin, Sigma, Trophy } from 'lucide-react';
import type { PeriodKey } from '@/types';
import { cn } from '@/lib/utils';
import { Button } from '@/components/ui/button';
import { Label } from '@/components/ui/label';
import { FilterTabs } from '@/components/common/FilterTabs';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { Section, PageTitle } from '@/components/common/PageHeader';
import { KpiCard } from '@/components/common/KpiCard';
import { Bar as ProgressBar } from '@/components/common/visual';
import { EmptyState } from '@/components/common/states';
import { ReportGrid } from '@/components/grid/ReportGrid';
import { Legend, SERIES } from '@/components/charts/chart-kit';
import { ChartSkeleton } from '@/components/charts/ChartSkeleton';
import { MapLegend, UzMap, sequentialColor } from '@/components/map/UzMap';
import { DataFilter, PeriodPicker } from '@/components/leader/PeriodPicker';
import { SmoothChart } from '@/components/leader/SmoothChartLazy';
import { DeltaPill } from '@/components/leader/DeltaPill';
import { ProvisionalBadge, ProvisionalCallout } from '@/components/leader/DataStatus';
import { useDeferred, useOrgs, useRegions, useSource } from '@/services/hooks';
import { dataFilterLabel, useDataFilter } from '@/services/dataFilter';
import { availablePeriods, codesFor, defaultPeriod, orgGrid, periodState, scopeData, type Src } from '@/services/analytics';
import { getModel, prepare, columnLabel } from '@/lib/validation';
import { deltaOf } from '@/lib/kpi';
import { fmtNum } from '@/lib/format';
import { comparePeriods, periodicityOf, periodShort, periodTitle } from '@/lib/periods';

// recharts og'ir — grafiklar alohida bo'lakda, sahifa chizilgandan keyin yuklanadi
const BreakdownBarChart = dynamic(() => import('./BreakdownBarChart').then((m) => m.BreakdownBarChart), { ssr: false, loading: () => <ChartSkeleton /> });

type Scope = { level: 'republic' } | { level: 'region'; regionId: string };

export default function StatisticsPage() {
  const src = useSource() as unknown as Src;
  const orgs = useOrgs();
  const regions = useRegions();
  const periods = useMemo(() => availablePeriods(src), [src]);
  const [period, setPeriod] = useState<PeriodKey | null>(null);
  const defP = useMemo(() => defaultPeriod(src, periods) ?? periods.at(-1)!, [src, periods]);
  const p = period ?? defP;
  const pState = useMemo(() => (p ? periodState(src, p) : null), [src, p]);
  const isProvisional = useMemo(() => (x: PeriodKey) => !periodState(src, x).final, [src]);
  // solishtirish — faqat shu davriylikdagi oldingi davrlar (H1 ↔ H1, chorak ↔ chorak)
  const comparable = useMemo(() => (p ? periods.filter((x) => x !== p && periodicityOf(x) === periodicityOf(p) && comparePeriods(x, p) < 0) : []), [periods, p]);
  const [compareSel, setCompare] = useState<PeriodKey[]>([]);
  const compare = useMemo(() => compareSel.filter((x) => comparable.includes(x)), [compareSel, comparable]);
  const codes = useMemo(() => codesFor(src, p), [src, p]);
  const [codeSel, setCode] = useState('');
  const code = codes.includes(codeSel) ? codeSel : codes[0];
  const [cell, setCell] = useState<{ row: string; col: string } | null>(null);
  const [scope, setScope] = useState<Scope>({ level: 'republic' });
  const [acceptedOnly, setAcceptedOnly] = useDataFilter();
  const [chart, setChart] = useState<'bar' | 'line' | 'map'>('bar');

  const monitored = useMemo(() => orgs.filter((o) => o.level !== 'national' && o.status === 'active'), [orgs]);
  const scopeOrgs = useMemo(() => (scope.level === 'republic' ? monitored : monitored.filter((o) => o.regionId === scope.regionId)), [scope, monitored]);
  const template = useMemo(() => {
    const id = src.indexes.byOrgPeriodCode.get(`${scopeOrgs[0]?.id}|${p}|${code}`) ?? [...src.indexes.byOrgPeriodCode.entries()].find(([k]) => k.endsWith(`|${code}`))?.[1];
    return id ? src.template(src.submission(id)!.templateId) ?? null : null;
  }, [src, scopeOrgs, p, code]);
  const model = useMemo(() => (template ? getModel(template) : null), [template]);

  const agg = useDeferred(() => {
    if (!template) return null;
    const sd = scopeData(src, p, scopeOrgs.map((o) => o.id), acceptedOnly, [code]);
    return { values: prepare({ template, values: sd.data[code] ?? {} }).grid.values, coverage: sd.coverage };
  }, [src, p, scopeOrgs, acceptedOnly, code, template]);

  const selCell = cell && model?.rowByCode.has(cell.row) && model.columnByPath.has(cell.col) ? cell : model ? { row: model.rows[0]?.code, col: model.leafColumns.find((c) => c.computed)?.path ?? model.leafColumns[0]?.path } : null;
  const allPeriods = useMemo(() => [...new Set([p, ...compare])].sort((a, b) => periods.indexOf(a) - periods.indexOf(b)), [p, compare, periods]);

  const breakdown = useDeferred(() => {
    if (!selCell) return null;
    const entities =
      scope.level === 'republic'
        ? regions.map((r) => ({ id: r.id, name: r.shortName, orgIds: monitored.filter((o) => o.regionId === r.id).map((o) => o.id), drill: true }))
        : scopeOrgs.map((o) => ({ id: o.id, name: o.shortName, orgIds: [o.id], drill: false }));
    const val = (orgIds: string[], per: PeriodKey) => {
      let s: number | null = null;
      for (const id of orgIds) {
        const v = orgGrid(src, per, id, code, acceptedOnly)?.[selCell.row]?.[selCell.col];
        if (typeof v === 'number') s = (s ?? 0) + v;
      }
      return s;
    };
    const rows = entities.map((e) => ({ ...e, values: Object.fromEntries(allPeriods.map((per) => [per, val(e.orgIds, per)])) as Record<string, number | null> }));
    const total = Object.fromEntries(allPeriods.map((per) => [per, val(scopeOrgs.map((o) => o.id), per)])) as Record<string, number | null>;
    return { rows, total };
  }, [src, selCell?.row, selCell?.col, scope, allPeriods, acceptedOnly, code, monitored, scopeOrgs]);

  if (!periods.length) return <EmptyState title="Statistika uchun ma'lumot yo'q" description="Hali qabul qilingan hisobotlar mavjud emas." />;

  const scopeName = scope.level === 'republic' ? 'Respublika' : regions.find((r) => r.id === scope.regionId)?.name ?? '';
  const last = allPeriods.at(-1)!;
  const first = allPeriods[0];
  // o'zgarish: tanlangan davr (eng so'nggisi) ↔ eng eski solishtirish davri; bir xil davriylik, |b| maxrajda
  const change = (v: Record<string, number | null>) => (allPeriods.length > 1 ? deltaOf(v[last], v[first], '%') : null);

  const exportOfficial = async () => {
    // xlsx og'ir — faqat eksport bosilganda yuklanadi
    const { buildSheet, downloadWorkbook } = await import('@/lib/excel/report');
    const sheets = codes
      .map((c) => {
        const sd = scopeData(src, p, scopeOrgs.map((o) => o.id), acceptedOnly, [c]);
        const id = [...src.indexes.byOrgPeriodCode.entries()].find(([k]) => k.endsWith(`|${p}|${c}`))?.[1];
        const t = id ? src.template(src.submission(id)!.templateId) : undefined;
        if (!t) return null;
        const values = prepare({ template: t, values: sd.data[c] ?? {} }).grid.values;
        return { name: c, ws: buildSheet(t, values, { title: `${c}. ${t.title}`, orgName: `${scopeName} bo'yicha jami`, period: periodTitle(p), subtitle: `Ma'lumotlar: ${dataFilterLabel(acceptedOnly)} · Qamrov: ${sd.coverage.included}/${sd.coverage.expected} hisobot · ${pState?.final ? "Yakuniy ma'lumot" : "Dastlabki ma'lumot — hisobot yuborish yopilmagan"}` }).ws };
      })
      .filter((x): x is NonNullable<typeof x> => Boolean(x));
    downloadWorkbook(sheets, `${scopeName.replace(/\s+/g, '_')}_${p}_shakllar`);
  };

  const chartData = (breakdown.value?.rows ?? []).map((r) => ({ name: r.name, value: r.values[last] ?? 0 })).sort((a, b) => b.value - a.value);
  const mapVals = scope.level === 'republic' ? Object.fromEntries((breakdown.value?.rows ?? []).map((r) => [r.id, r.values[last]])) : {};
  const mv = Object.values(mapVals).filter((x): x is number => x !== null);
  const [mn, mx] = [Math.min(...mv), Math.max(...mv)];

  // KPI va kesim hisoblari (joriy — oxirgi tanlangan davr)
  const entityWord = scope.level === 'republic' ? 'hudud' : 'tashkilot';
  const totalLast = breakdown.value?.total[last] ?? null;
  const withVals = (breakdown.value?.rows ?? []).filter((r) => r.values[last] !== null);
  const top = [...withVals].sort((a, b) => (b.values[last] ?? 0) - (a.values[last] ?? 0));
  const avg = withVals.length ? withVals.reduce((a, r) => a + (r.values[last] ?? 0), 0) / withVals.length : null;
  const shareSum = withVals.reduce((a, r) => a + Math.max(0, r.values[last] ?? 0), 0);
  // chiziqli grafik: yetakchi 3 ta birlik davrlar bo'yicha
  const lineTop = top.slice(0, 3);
  const lineSeries = lineTop.map((r, i) => ({ key: r.id, name: r.name, color: SERIES[i], area: i === 0 }));
  const lineData = allPeriods.map((per) => ({ period: periodShort(per), ...Object.fromEntries(lineTop.map((r) => [r.id, r.values[per]])) }));
  const rowLabel = selCell && model ? `${model.rowByCode.get(selCell.row)?.node.label} › ${columnLabel(model, selCell.col)}` : 'Kesim';
  const cov = agg.value?.coverage;

  return (
    <div className="space-y-6">
      <PageTitle>Statistika</PageTitle>
      {/* ── amallar qatori ── */}
      <div className="flex flex-wrap items-center gap-2.5">
        <PeriodPicker
          periods={periods}
          value={p}
          provisional={isProvisional}
          onChange={(v) => {
            setPeriod(v);
            setCompare([]);
          }}
        />
        {pState && <ProvisionalBadge state={pState} acceptedOnly={acceptedOnly} />}
        <nav aria-label="Kesim darajasi" className="flex min-w-0 items-center gap-1 text-[13px]">
          <button
            type="button"
            className={cn('inline-flex h-8 items-center gap-1.5 rounded-[8px] px-2.5 font-medium transition-colors', scope.level === 'republic' ? 'bg-[var(--color-primary-soft)] text-[var(--color-primary-hex)]' : 'text-muted-foreground hover:bg-secondary hover:text-foreground')}
            onClick={() => setScope({ level: 'republic' })}
          >
            <Globe2 className="size-3.5" /> Respublika
          </button>
          {scope.level === 'region' && (
            <>
              <ChevronRight className="size-3.5 shrink-0 text-[var(--color-text-faint)]" />
              <span className="inline-flex h-8 min-w-0 items-center gap-1.5 rounded-[8px] bg-[var(--color-primary-soft)] px-2.5 font-medium text-[var(--color-primary-hex)]">
                <MapPin className="size-3.5 shrink-0" /> <span className="truncate">{scopeName}</span>
              </span>
            </>
          )}
        </nav>
        <div className="ml-auto flex flex-wrap items-center gap-2.5">
          <DataFilter acceptedOnly={acceptedOnly} onAcceptedOnly={setAcceptedOnly} />
          <Button onClick={exportOfficial}>
            <Download /> Eksport <span className="hidden sm:inline">(barcha shakllar)</span>
          </Button>
        </div>
      </div>

      {pState && <ProvisionalCallout state={pState} acceptedOnly={acceptedOnly} onPickFinal={period && period !== defP ? () => setPeriod(null) : undefined} />}

      {/* ── KPI kartalari ── */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <KpiCard
          icon={<FileCheck2 />}
          accent="green"
          label="Hisobotlar qamrovi"
          value={cov ? `${cov.included}/${cov.expected}` : '…'}
          progress={cov ? cov.included / Math.max(1, cov.expected) : undefined}
          sub={`${acceptedOnly ? 'qabul qilingan' : 'yuborilgan'} · ${code}`}
        />
        <KpiCard
          icon={<Sigma />}
          accent="rose"
          label={`${scopeName} jami`}
          value={fmtNum(totalLast, 0)}
          delta={breakdown.value ? change(breakdown.value.total) : null}
          sub={allPeriods.length > 1 ? `${periodShort(first)} ga nisbatan` : periodShort(last)}
        />
        <KpiCard icon={<Trophy />} accent="amber" label={`Eng yuqori ${entityWord}`} value={<span className="block max-w-full truncate">{top[0]?.name ?? '—'}</span>} sub={top[0] ? `${fmtNum(top[0].values[last], 0)} · ${periodShort(last)}` : undefined} />
        <KpiCard icon={<Hash />} accent="violet" label={`O'rtacha (${entityWord} boshiga)`} value={fmtNum(avg, avg !== null && avg < 100 ? 1 : 0)} sub={`${withVals.length} ta ${entityWord} ma'lumoti`} />
      </div>

      {/* ── ko'rsatkich tanlovi ── */}
      <Section title="Ko'rsatkich" description="Shakl → qator → ustun. Yig'ma jadvaldagi katakni bosib ham tanlash mumkin.">
        <div className="grid gap-x-4 gap-y-4 sm:grid-cols-2 xl:grid-cols-[minmax(0,0.6fr)_minmax(0,1.4fr)_minmax(0,1fr)]">
          <div className="min-w-0 space-y-1.5">
            <Label htmlFor="stat-form" className="text-[13px] font-medium text-muted-foreground">Shakl</Label>
            <Select
              value={code}
              onValueChange={(v) => {
                setCode(v);
                setCell(null);
              }}
            >
              <SelectTrigger id="stat-form" className="w-full">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {codes.map((c) => (
                  <SelectItem key={c} value={c}>
                    {c}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          {model && selCell && (
            <>
              <div className="min-w-0 space-y-1.5">
                <Label htmlFor="stat-row" className="text-[13px] font-medium text-muted-foreground">Ko&apos;rsatkich (qator)</Label>
                <Select value={selCell.row} onValueChange={(v) => setCell({ row: v, col: selCell.col })}>
                  <SelectTrigger id="stat-row" className="w-full">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {model.rows.map((r) => (
                      <SelectItem key={r.code} value={r.code}>
                        {' '.repeat(r.depth * 2)}
                        {r.code}. {r.node.label.slice(0, 50)}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
              <div className="min-w-0 space-y-1.5">
                <Label htmlFor="stat-col" className="text-[13px] font-medium text-muted-foreground">Ustun</Label>
                <Select value={selCell.col} onValueChange={(v) => setCell({ row: selCell.row, col: v })}>
                  <SelectTrigger id="stat-col" className="w-full">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {model.leafColumns.map((c) => (
                      <SelectItem key={c.path} value={c.path}>
                        {c.labels.join(' › ')}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
            </>
          )}
        </div>
        <div className="mt-5 flex flex-col gap-2 border-t pt-4 sm:flex-row sm:items-center sm:gap-3">
          <span className="shrink-0 text-[13px] font-medium text-muted-foreground">Solishtirish davrlari</span>
          {comparable.length === 0 && (
            <span className="text-[12.5px] text-[var(--color-text-faint)]">Shu davriylikdagi oldingi davr yo&apos;q — turli uzunlikdagi davrlar solishtirilmaydi</span>
          )}
          <div className="flex flex-wrap gap-1.5">
            {comparable
              .slice(-7)
              .map((x) => {
                const on = compare.includes(x);
                return (
                  <button
                    key={x}
                    type="button"
                    aria-pressed={on}
                    onClick={() => setCompare((c) => (c.includes(x) ? c.filter((y) => y !== x) : [...c, x]))}
                    className={cn(
                      'inline-flex h-8 items-center rounded-[8px] border px-2.5 text-[12.5px] font-medium transition-colors',
                      on ? 'border-[var(--color-primary-ghost)] bg-[var(--color-primary-soft)] text-[var(--color-primary-hex)]' : 'border-input bg-card text-muted-foreground hover:bg-secondary hover:text-foreground',
                    )}
                  >
                    {periodShort(x)}
                    {isProvisional(x) ? '*' : ''}
                  </button>
                );
              })}
          </div>
        </div>
      </Section>

      {/* ── grafik + ulushlar ── */}
      <div className="grid gap-5 xl:grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)]">
        <Section
          className="flex flex-col"
          bodyClassName="flex flex-1 flex-col"
          title={rowLabel}
          description={scope.level === 'republic' ? 'Hududlar kesimi — hududni bosing (drill-down)' : 'Tashkilotlar kesimi'}
          actions={
            <FilterTabs
              value={chart}
              onValueChange={setChart}
              label="Grafik turi"
              options={[
                { value: 'bar', label: 'Ustunli' },
                { value: 'line', label: 'Dinamika' },
                { value: 'map', label: 'Xarita', disabled: scope.level !== 'republic' },
              ]}
            />
          }
        >
          <div className="mb-4 flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
            <div className="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-1">
              <span className="text-[28px] leading-none font-semibold tracking-[-0.02em] tabular">{fmtNum(totalLast, 0)}</span>
              {breakdown.value && allPeriods.length > 1 && <DeltaPill value={change(breakdown.value.total)} />}
              <span className="text-[13px] text-muted-foreground">
                {scopeName} jami · {periodShort(last)}
              </span>
            </div>
            {chart === 'line' && lineSeries.length > 0 && <Legend items={lineSeries.map((x) => ({ label: x.name, color: x.color }))} />}
          </div>
          {!breakdown.value ? (
            <div className="skeleton-shimmer h-[280px] rounded-xl" />
          ) : chart === 'bar' ? (
            // keng ekranda yonidagi "Ulushlar" balandligigacha cho'ziladi — pastda bo'sh joy qolmaydi
            <div className="h-[280px] xl:h-auto xl:min-h-[280px] xl:flex-1">
              <BreakdownBarChart data={chartData.slice(0, 20)} name={periodShort(last)} />
            </div>
          ) : chart === 'line' ? (
            allPeriods.length < 2 ? (
              <EmptyState title="Solishtirish davrini tanlang" description="Dinamikani ko'rish uchun yuqoridagi “Solishtirish davrlari” dan kamida bitta davrni belgilang." className="h-[280px] border-0" />
            ) : (
              <SmoothChart data={lineData} xKey="period" series={lineSeries} highlight={periodShort(last)} height={280} format={(v) => fmtNum(v, 0)} />
            )
          ) : scope.level === 'republic' ? (
            <>
              <UzMap regions={regions} fill={(id) => (mapVals[id] === null || mapVals[id] === undefined ? undefined : sequentialColor(mx === mn ? 0.6 : (mapVals[id]! - mn) / (mx - mn)))} onClick={(id) => setScope({ level: 'region', regionId: id })}
                regionLabel={(id) => `${regions.find((r) => r.id === id)?.name ?? id}: ${mapVals[id] === null || mapVals[id] === undefined ? "ma'lumot yo'q" : fmtNum(mapVals[id]!, 0)}`}
                height={280}
              />
              {mv.length > 0 && <MapLegend className="mt-4 border-t pt-4" min={fmtNum(mn, 0)} max={fmtNum(mx, 0)} />}
            </>
          ) : null}
        </Section>

        <Section title="Ulushlar" description={`${scopeName} jamidagi ulush · ${periodShort(last)}`} bodyClassName="p-0">
          {!breakdown.value ? (
            <div className="p-5">
              <div className="skeleton-shimmer h-64 rounded-xl" />
            </div>
          ) : top.length === 0 ? (
            <div className="p-5">
              <EmptyState title="Ma'lumot yo'q" className="border-0" />
            </div>
          ) : (
            <ul className="scroll-fade-b max-h-[420px] divide-y overflow-y-auto pb-4">
              {top.map((r) => {
                const share = shareSum ? Math.max(0, r.values[last] ?? 0) / shareSum : 0;
                return (
                  <li key={r.id}>
                    <button
                      type="button"
                      disabled={!r.drill}
                      onClick={() => r.drill && setScope({ level: 'region', regionId: r.id })}
                      className="block w-full px-5 py-3 text-left transition-colors enabled:hover:bg-secondary/60 disabled:cursor-default"
                    >
                      <span className="flex items-center gap-3 text-[14px]">
                        <span className="min-w-0 flex-1 truncate">{r.name}</span>
                        <span className="shrink-0 text-[13px] text-muted-foreground tabular">{fmtNum(share * 100, 1)}%</span>
                      </span>
                      <ProgressBar value={Math.max(0, r.values[last] ?? 0) / Math.max(1e-9, top[0].values[last] ?? 0)} className="mt-2" />
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
        </Section>
      </div>

      {/* ── yig'ma jadval + kesim jadvali ── */}
      <div className="grid gap-5 2xl:grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)]">
        <Section title={`${scopeName} bo'yicha jami · ${code} · ${periodTitle(p)}`} description="Katakni bosing — ko'rsatkich tanlanadi">
          {!template || !model ? (
            <EmptyState title="Bu davrda shakl yo'q" />
          ) : !agg.value ? (
            <div className="skeleton-shimmer h-80 rounded-xl" />
          ) : (
            <ReportGrid
              template={template}
              model={model}
              values={agg.value.values}
              resolved={agg.value.values}
              findings={[]}
              readOnly
              highlight={selCell ? new Set([`${selCell.row}/${selCell.col}`]) : undefined}
              onCellClick={(row, col) => setCell({ row, col })}
              maxHeight="52vh"
            />
          )}
        </Section>

        <Section title="Kesim jadvali" description={scope.level === 'republic' ? 'Hudud qatorini bosing — tashkilotlar kesimi' : 'Tashkilotlar bo\'yicha'} bodyClassName="p-0">
          {!breakdown.value ? (
            <div className="p-5">
              <div className="skeleton-shimmer h-64 rounded-xl" />
            </div>
          ) : (
            <div tabIndex={0} role="region" aria-label="Kesim jadvali" className="max-h-[560px] overflow-auto rounded-b-2xl px-4 pt-4 pb-2 outline-none focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:ring-inset">
              <table className="w-full border-separate border-spacing-0 text-[13.5px]">
                <thead className="sticky top-0 z-[1]">
                  <tr className="[&>th]:h-10 [&>th]:border-y [&>th]:bg-secondary [&>th]:px-3 [&>th]:text-[13px] [&>th]:font-medium [&>th]:whitespace-nowrap [&>th]:text-muted-foreground [&>th:first-child]:rounded-l-[10px] [&>th:first-child]:border-l [&>th:last-child]:rounded-r-[10px] [&>th:last-child]:border-r">
                    <th className="text-left">{scope.level === 'republic' ? 'Hudud' : 'Tashkilot'}</th>
                    {allPeriods.map((per) => (
                      <th key={per} className="text-right">
                        {periodShort(per)}
                      </th>
                    ))}
                    {allPeriods.length > 1 && <th className="text-right">O&apos;zgarish</th>}
                  </tr>
                </thead>
                <tbody>
                  <tr className="font-semibold [&>td]:border-b [&>td]:bg-[var(--color-primary-soft)] [&>td]:px-3 [&>td]:py-2.5 [&>td:first-child]:rounded-l-[10px] [&>td:last-child]:rounded-r-[10px]">
                    <td>{scopeName} jami</td>
                    {allPeriods.map((per) => (
                      <td key={per} className="text-right tabular">
                        {fmtNum(breakdown.value!.total[per], 0)}
                      </td>
                    ))}
                    {allPeriods.length > 1 && <ChangeCell v={change(breakdown.value.total)} />}
                  </tr>
                  {breakdown.value.rows.map((r) => (
                    <tr
                      key={r.id}
                      className={cn('transition-colors [&>td]:border-b [&>td]:px-3 [&>td]:py-2.5 [&:last-child>td]:border-b-0', r.drill && 'group cursor-pointer hover:[&>td]:bg-secondary/60')}
                      onClick={() => r.drill && setScope({ level: 'region', regionId: r.id })}
                    >
                      <td className="max-w-52 truncate">
                        {r.name}
                        {r.drill && <ChevronRight className="ml-1 inline size-3 text-[var(--color-text-faint)] transition group-hover:translate-x-0.5" />}
                      </td>
                      {allPeriods.map((per) => (
                        <td key={per} className="text-right tabular">
                          {fmtNum(r.values[per], 0)}
                        </td>
                      ))}
                      {allPeriods.length > 1 && <ChangeCell v={change(r.values)} />}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Section>
      </div>
    </div>
  );
}

function ChangeCell({ v }: { v: number | null }) {
  return (
    <td className="text-right">
      <DeltaPill value={v} signed />
    </td>
  );
}
