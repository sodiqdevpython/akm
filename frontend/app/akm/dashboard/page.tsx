'use client';

// A1. AKM bosh sahifasi (Trendora "Dashboard"):
// amallar qatori → 4 ta KPI → ball dinamikasi grafigi + shakllar jarayoni → muddatlar taqvimi + e'tibor talab qiladi.

import { useMemo, useState, type ReactNode } from 'react';
import Link from 'next/link';
import dynamic from 'next/dynamic';
import {
  ArrowDown,
  ArrowUp,
  Award,
  Building2,
  CalendarClock,
  CalendarDays,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  ClipboardList,
  FilePlus2,
  Medal,
  Minus,
  PenLine,
  RotateCcw,
  Send,
  TrendingUp,
} from 'lucide-react';
import { cn } from '@/lib/utils';
import { Button } from '@/components/ui/button';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { Section, PageTitle } from '@/components/common/PageHeader';
import { KpiCard } from '@/components/common/KpiCard';
import { EmptyState, PageSkeleton } from '@/components/common/states';
import { TONE, type Tone } from '@/components/common/badges';
import { Legend } from '@/components/charts/chart-kit';
import { ChartSkeleton } from '@/components/charts/ChartSkeleton';
import { useCampaignResults, useCampaigns, useCurrentOrg, useNow, useOrgActiveCampaign, useOrgSubmissions, useOrgs, useRegionResults, useSource } from '@/services/hooks';
import { isServerMode } from '@/services/sync';
import { rankOf } from '@/services/regionResults';
import { useDb } from '@/services/store';
import { effectiveDeadline, isMyNotification } from '@/services/api';
import { fillRatio, orgCampaignResult } from '@/services/evaluation';
import { deadlineInfo, fmtNum } from '@/lib/format';
import { comparePeriods, periodShort, periodTitle } from '@/lib/periods';
import { profileCompleteness } from '@/lib/profile';
import type { SubmissionRecord } from '@/services/mock/world';

// recharts og'ir — grafik alohida bo'lakda, sahifa chizilgandan keyin yuklanadi
const ScoreChart = dynamic(() => import('./ScoreChart').then((m) => m.ScoreChart), { ssr: false, loading: () => <ChartSkeleton /> });

const SENT = ['submitted', 'in_review', 'accepted'];
const WEEK = ['Du', 'Se', 'Ch', 'Pa', 'Ju', 'Sh', 'Ya'];
const MONTHS = ['yanvar', 'fevral', 'mart', 'aprel', 'may', 'iyun', 'iyul', 'avgust', 'sentabr', 'oktabr', 'noyabr', 'dekabr'];
const KIND_LABEL: Record<string, string> = { Q: 'Choraklar', H: 'Yarim yilliklar', Y: 'Yillar', all: 'Barcha davrlar' };

function periodKind(p: string): string {
  return p.includes('Q') ? 'Q' : p.includes('H') ? 'H' : 'Y';
}
const pad = (n: number) => String(n).padStart(2, '0');
const hhmm = (d: Date) => `${pad(d.getHours())}:${pad(d.getMinutes())}`;
const ddmm = (d: Date) => `${pad(d.getDate())}.${pad(d.getMonth() + 1)}`;
const sameDay = (a: Date, b: Date) => a.getFullYear() === b.getFullYear() && a.getMonth() === b.getMonth() && a.getDate() === b.getDate();

/** Holat → segment rangi (Trendora seriya ranglari) */
const FORM_BAR: Record<SubmissionRecord['status'], string> = {
  accepted: 'bg-[var(--series-4)]',
  submitted: 'bg-[var(--series-1)]',
  in_review: 'bg-[var(--series-1)]',
  returned: 'bg-[var(--series-3)]',
  draft: 'bg-[var(--series-2)]',
  not_started: 'bg-[var(--series-2)]',
  missed: 'bg-[var(--color-error)]',
};

type EvTone = 'pink' | 'amber' | 'green' | 'violet';
interface CalEvent {
  key: string;
  date: Date;
  title: string;
  tone: EvTone;
  href?: string;
}
const EV_CHIP: Record<EvTone, string> = {
  pink: 'border-l-[var(--brand)] bg-[var(--color-primary-soft)]',
  amber: 'border-l-[var(--series-3)] bg-[var(--tone-amber-bg)]',
  green: 'border-l-[var(--series-4)] bg-[var(--tone-green-bg)]',
  violet: 'border-l-[var(--series-1)] bg-[var(--tone-violet-bg)]',
};
const EV_DOT: Record<EvTone, string> = {
  pink: 'bg-[var(--brand)]',
  amber: 'bg-[var(--series-3)]',
  green: 'bg-[var(--series-4)]',
  violet: 'bg-[var(--series-1)]',
};
const EV_RANK: Record<EvTone, number> = { pink: 0, amber: 1, green: 2, violet: 3 };

export default function AkmDashboard() {
  const org = useCurrentOrg();
  const src = useSource();
  const campaign = useOrgActiveCampaign(org?.id);
  const campaigns = useCampaigns();
  const subs = useOrgSubmissions(campaign?.id, org?.id);
  const now = useNow(60_000);
  const orgs = useOrgs();
  const notifications = useDb((s) => s.notifications);
  const [kindSel, setKindSel] = useState<string | null>(null);
  const [monthOffset, setMonthOffset] = useState(0);

  // server rejimida boshqa tashkilotlar hisobotlari brauzerda yo'q — hudud reytingi serverdan (/api/akm/results)
  const server = isServerMode();
  const regionOrgIds = useMemo(() => (org && !server ? orgs.filter((o) => o.regionId === org.regionId && o.level !== 'national' && o.status === 'active').map((o) => o.id) : []), [orgs, org, server]);
  const { results, ready: localReady } = useCampaignResults(server ? null : campaign?.id, regionOrgIds);
  const my = useMemo(() => (campaign && org ? orgCampaignResult(src, campaign.id, org.id) : null), [src, campaign, org]);

  // ball tarixi (tashkilot qatnashgan e'lonlar, davr tartibida)
  const history = useMemo(() => {
    if (!org) return [];
    return campaigns
      .filter((c) => c.status !== 'draft' && src.orgSubmissions(c.id, org.id).length)
      .sort((a, b) => comparePeriods(a.period, b.period))
      .map((c) => {
        const r = orgCampaignResult(src, c.id, org.id);
        return { id: c.id, period: periodShort(c.period), kind: periodKind(c.period), score: r?.score?.total ?? null, fill: r ? Math.round(r.completeness * 100) : null };
      })
      .filter((p): p is { id: string; period: string; kind: string; score: number; fill: number | null } => p.score !== null);
  }, [campaigns, src, org]);

  // bir xil turdagi oldingi davr (KPI solishtirish uchun)
  const kind = campaign ? periodKind(campaign.period) : null;
  const prev = useMemo(() => history.filter((h) => h.kind === kind && h.id !== campaign?.id).at(-1) ?? null, [history, kind, campaign?.id]);
  const prevResults = useCampaignResults(server ? null : prev?.id, regionOrgIds);
  const remote = useRegionResults([campaign?.id, prev?.id], server);

  const rankIn = (map: Map<string, { orgId: string; score: { total: number } | null }>) => {
    if (!org) return null;
    const list = [...map.values()].filter((r) => r.score).sort((a, b) => b.score!.total - a.score!.total);
    const i = list.findIndex((r) => r.orgId === org.id);
    return i >= 0 ? { pos: i + 1, of: list.length } : null;
  };
  const ready = server ? Boolean(campaign && remote.results.has(campaign.id)) : localReady;
  const rank = server ? rankOf(campaign ? remote.results.get(campaign.id) : null, org?.id) : ready ? rankIn(results) : null;
  const prevRank = server ? rankOf(prev ? remote.results.get(prev.id) : null, org?.id) : prevResults.ready ? rankIn(prevResults.results) : null;

  if (!org) return <PageSkeleton />;

  const code = (s: SubmissionRecord) => src.template(s.templateId)?.code ?? '';
  const returned = subs.filter((s) => s.status === 'returned');
  const drafts = subs.filter((s) => s.status === 'draft');
  const notStarted = subs.filter((s) => s.status === 'not_started');
  const accepted = subs.filter((s) => s.status === 'accepted');
  const inReview = subs.filter((s) => s.status === 'submitted' || s.status === 'in_review');
  const sent = subs.filter((s) => SENT.includes(s.status)).length;
  const profile = profileCompleteness(org);
  const deadline = campaign ? new Date(effectiveDeadline(campaign, org.id)) : null;
  const dl = deadline ? deadlineInfo(deadline.toISOString(), now) : null;
  const unread = notifications.filter((n) => isMyNotification(n, 'akm', org.id) && !n.read);

  // bir xil turdagi davrlar bilan solishtirish
  const sameKind = history.filter((h) => h.kind === kind);
  const curScore = my?.score?.total ?? null;
  // ball o'zgarishi — ballda (nisbiy % emas): 72 → 80 = +8 ball
  const delta = curScore !== null && prev ? curScore - prev.score : null;
  const rankDelta = rank && prevRank ? prevRank.pos - rank.pos : null;

  // eslatma: grafik ma'lumotlarida "fill" kaliti ishlatilmaydi — recharts uni SVG rangi sifatida qabul qiladi
  // grafik: standart — joriy turdagi davrlar (kamida 4 ta bo'lsa), aks holda barcha davrlar (joriy ustun ko'rinishi uchun)
  const kindsAvailable = ['Q', 'H', 'Y'].filter((k) => history.some((h) => h.kind === k));
  const autoKind = kind && sameKind.length >= 4 ? kind : kindsAvailable.length > 1 ? 'all' : (kindsAvailable[0] ?? 'Q');
  const chartKind = kindSel ?? autoKind;
  let shown = (chartKind === 'all' ? history : history.filter((h) => h.kind === chartKind)).slice(-8);
  if (!shown.length) shown = history.slice(-8);
  const avg = shown.length ? shown.reduce((a, b) => a + b.score, 0) / shown.length : null;
  const lo = shown.length ? Math.max(0, Math.floor((Math.min(...shown.flatMap((s) => [s.score, s.fill ?? s.score])) - 5) / 10) * 10) : 0;
  const chartData = shown.map((b) => ({ label: b.period.replace(/^20(\d\d) /, "'$1 "), score: b.score, comp: b.fill, hl: b.id === campaign?.id ? [lo, 100] : null }));
  const inShown = shown.some((s) => s.id === campaign?.id);
  const lastShown = shown.at(-1) ?? null;
  const headline = inShown ? curScore : (lastShown?.score ?? null);

  const formRows = subs
    .map((s) => ({ s, code: code(s), title: src.template(s.templateId)?.title ?? '', fill: fillRatio(src, s) }))
    .sort((a, b) => a.code.localeCompare(b.code, 'uz', { numeric: true }));

  const nextForm = returned[0] ?? drafts[0] ?? notStarted[0] ?? null;

  // taqvim voqealari (joriy e'lon bo'yicha, haqiqiy sanalar)
  const events: CalEvent[] = [];
  if (campaign) events.push({ key: 'open', date: new Date(campaign.opensAt), title: "Hisobot yuborildi", tone: 'violet', href: '/akm/reports' });
  if (deadline) events.push({ key: 'deadline', date: deadline, title: 'Hisobotlarni yuborish muddati', tone: 'pink', href: '/akm/reports' });
  for (const s of subs) {
    for (const h of s.history) {
      if (h.to === 'returned') events.push({ key: h.id, date: new Date(h.at), title: `${code(s)} qaytarildi`, tone: 'amber', href: `/akm/reports/${s.id}` });
      else if (h.to === 'accepted') events.push({ key: h.id, date: new Date(h.at), title: `${code(s)} qabul qilindi`, tone: 'green', href: `/akm/reports/${s.id}` });
    }
  }
  const base = deadline && !dl?.overdue ? deadline : now;
  const month = new Date(base.getFullYear(), base.getMonth() + monthOffset, 1);
  const monthEvents = events.filter((e) => e.date.getFullYear() === month.getFullYear() && e.date.getMonth() === month.getMonth()).sort((a, b) => a.date.getTime() - b.date.getTime());

  // e'tibor talab qiladigan ishlar
  const attention: { key: string; icon: ReactNode; title: string; sub: string; badge: string; tone: Tone; href: string }[] = [
    ...returned.map((s) => ({ key: s.id, icon: <RotateCcw />, title: `${code(s)} — qaytarilgan`, sub: src.template(s.templateId)?.title ?? '', badge: 'Tuzatish kerak', tone: 'rose' as const, href: `/akm/reports/${s.id}` })),
    ...drafts.map((s) => ({ key: s.id, icon: <PenLine />, title: `${code(s)} — qoralama`, sub: `${Math.round(fillRatio(src, s) * 100)}% to'ldirilgan · ${src.template(s.templateId)?.title ?? ''}`, badge: 'Yakunlash', tone: 'amber' as const, href: `/akm/reports/${s.id}` })),
    ...notStarted.map((s) => ({ key: s.id, icon: <ClipboardList />, title: `${code(s)} — boshlanmagan`, sub: src.template(s.templateId)?.title ?? '', badge: 'Boshlash', tone: 'blue' as const, href: `/akm/reports/${s.id}` })),
    ...(profile.pct < 100 ? [{ key: 'profile', icon: <Building2 />, title: `Kutubxona profili — ${profile.pct}%`, sub: `To'ldirilmagan: ${profile.missing.join(', ')}`, badge: "To'ldirish", tone: 'violet' as const, href: '/akm/profile' }] : []),
  ];
  const prio = { high: returned.length, mid: drafts.length, low: notStarted.length + (profile.pct < 100 ? 1 : 0) };
  const prioTotal = prio.high + prio.mid + prio.low;

  return (
    <div className="space-y-6">
      <PageTitle>Bosh sahifa</PageTitle>
      {/* amallar qatori */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="inline-flex h-10 max-w-full min-w-0 items-center gap-2 self-start rounded-[10px] border border-input bg-card px-3 text-[14px] font-medium shadow-[var(--shadow-xs)] sm:self-auto">
          <CalendarDays className="size-4 shrink-0 text-muted-foreground" />
          <span className="min-w-0 truncate">{campaign ? periodTitle(campaign.period) : "Faol hisobot yuborish yo'q"}</span>
          {deadline && dl && (
            <>
              <span className="h-4 w-px shrink-0 bg-border" />
              <span className={cn('shrink-0 tabular', dl.tone === 'overdue' ? 'text-[var(--tone-rose-fg)]' : dl.tone === 'soon' ? 'text-[var(--tone-amber-fg)]' : 'text-muted-foreground')}>
                muddat {ddmm(deadline)} · {hhmm(deadline)}
              </span>
            </>
          )}
        </div>
        <div className="flex flex-wrap gap-2.5">
          <Button asChild variant="outline" className="flex-1 sm:flex-none">
            <Link href="/akm/scores">
              <TrendingUp /> Ballarim
            </Link>
          </Button>
          <Button asChild className="flex-1 sm:flex-none">
            <Link href={nextForm ? `/akm/reports/${nextForm.id}` : '/akm/reports'}>
              {nextForm?.status === 'returned' ? <RotateCcw /> : <FilePlus2 />}
              {nextForm?.status === 'returned' ? `${code(nextForm)} ni tuzatish` : nextForm ? "Hisobotni to'ldirish" : 'Hisobotlarim'}
            </Link>
          </Button>
        </div>
      </div>

      {/* KPI qatori */}
      <div className="grid grid-cols-2 gap-3 sm:gap-4 xl:grid-cols-4">
        <KpiCard
          label="Kutilayotgan ball"
          value={curScore !== null ? fmtNum(curScore, 1) : '—'}
          delta={delta}
          deltaUnit="ball"
          sub={prev ? `${prev.period} ga nisbatan` : "hisobot yuborish bo'yicha vaznli"}
          icon={<Award />}
          href="/akm/scores"
        />
        <KpiCard
          label="Yuborilgan shakllar"
          value={`${sent}/${subs.length}`}
          sub={`${accepted.length} tasi qabul qilingan`}
          icon={<Send />}
          accent="green"
          progress={subs.length ? sent / subs.length : null}
          href="/akm/reports"
        />
        <KpiCard
          label="Hududdagi o'rin"
          value={rank ? `${rank.pos}/${rank.of}` : ready ? '—' : '…'}
          sub={<RankChange delta={rankDelta} prev={prev?.period} />}
          icon={<Medal />}
          href="/akm/region"
        />
        <KpiCard
          label="Muddatgacha"
          value={dl ? (dl.overdue ? "O'tgan" : `${dl.days} kun`) : '—'}
          sub={deadline ? `${ddmm(deadline)} · ${hhmm(deadline)} gacha` : "faol hisobot yuborish yo'q"}
          icon={<CalendarClock />}
          tone={dl && dl.tone !== 'ok' ? 'warn' : undefined}
        />
      </div>

      <div className="grid gap-5 xl:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
        {/* ball dinamikasi */}
        <Section
          title="Ball dinamikasi"
          className="flex flex-col"
          bodyClassName="flex flex-1 flex-col p-0"
          actions={
            kindsAvailable.length > 0 && (
              <Select value={chartKind} onValueChange={setKindSel}>
                <SelectTrigger size="sm" className="w-[150px]" aria-label="Davr turi">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent position="popper" align="end">
                  {kindsAvailable.map((k) => (
                    <SelectItem key={k} value={k}>
                      {KIND_LABEL[k]}
                    </SelectItem>
                  ))}
                  {kindsAvailable.length > 1 && <SelectItem value="all">{KIND_LABEL.all}</SelectItem>}
                </SelectContent>
              </Select>
            )
          }
        >
          {shown.length ? (
            <div className="flex flex-1 flex-col px-5 pt-4 pb-3">
              <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
                <div className="flex min-w-0 flex-wrap items-center gap-2">
                  <span className="text-[28px] leading-none font-semibold tracking-[-0.02em] tabular">{headline !== null ? fmtNum(headline, 1) : '—'}</span>
                  {inShown && delta !== null && <DeltaPill value={delta} />}
                  <span className="text-[13px] text-muted-foreground">
                    {inShown ? (prev ? `${prev.period} ga nisbatan` : 'joriy davr') : lastShown?.period}
                    {avg !== null && ` · o'rtacha ${fmtNum(avg, 1)}`}
                  </span>
                </div>
                <Legend
                  items={[
                    { label: 'Ball', color: 'var(--series-1)' },
                    { label: "To'ldirilganlik, %", color: 'var(--series-2)' },
                  ]}
                />
              </div>
              <div className="mt-4 h-[260px] min-w-0 xl:h-auto xl:min-h-[260px] xl:flex-1">
                <ScoreChart data={chartData} lo={lo} />
              </div>
            </div>
          ) : (
            <div className="p-5">
              <EmptyState title="Hali ball yo'q" description="Birinchi hisobot qabul qilingach dinamika shu yerda ko'rinadi." icon={<TrendingUp />} className="border-0" />
            </div>
          )}
        </Section>

        {/* shakllar jarayoni — segmentlar */}
        <Section
          title="Shakllar jarayoni"
          actions={
            <Button asChild variant="outline" size="sm">
              <Link href="/akm/reports">Barchasi</Link>
            </Button>
          }
        >
          {formRows.length ? (
            <div className="flex h-full flex-col">
              <ul className="space-y-4">
                {formRows.map((r) => {
                  const pct = Math.round(r.fill * 100);
                  return (
                    <li key={r.s.id}>
                      <Link href={`/akm/reports/${r.s.id}`} className="group block rounded-lg outline-none focus-visible:ring-3 focus-visible:ring-ring/30">
                        <span className="flex items-center justify-between gap-3 text-[14px]">
                          <span className="flex min-w-0 items-center gap-2">
                            <span className="shrink-0 font-medium tabular">{r.code}</span>
                            <span className="truncate text-muted-foreground group-hover:text-foreground">{r.title}</span>
                          </span>
                          <span className="shrink-0 text-[13px] text-muted-foreground tabular">{pct}%</span>
                        </span>
                        <span className="mt-2 block h-2 overflow-hidden rounded-full bg-[var(--chart-grid)]">
                          <span className={cn('block h-full rounded-full transition-[width] duration-500', FORM_BAR[r.s.status])} style={{ width: `${pct}%` }} />
                        </span>
                      </Link>
                    </li>
                  );
                })}
              </ul>
              <div className="mt-5 border-t pt-4">
                <Legend
                  items={[
                    { label: `Qabul ${accepted.length}`, color: 'var(--series-4)' },
                    { label: `Ko'rilmoqda ${inReview.length}`, color: 'var(--series-1)' },
                    { label: `Qaytarilgan ${returned.length}`, color: 'var(--series-3)' },
                    { label: `To'ldirilmoqda ${drafts.length + notStarted.length}`, color: 'var(--series-2)' },
                  ]}
                />
              </div>
            </div>
          ) : (
            <EmptyState title="Faol hisobot yuborish yo'q" description="Yangi hisobot yuborish chiqqanda shakllar shu yerda ko'rinadi." className="border-0 py-8" />
          )}
        </Section>
      </div>

      <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.25fr)]">
        {/* muddatlar taqvimi */}
        <Section
          title="Muddatlar taqvimi"
          actions={
            <div className="flex items-center gap-1.5">
              <span className="mr-1 text-[13px] font-medium capitalize tabular">
                {MONTHS[month.getMonth()]} {month.getFullYear()}
              </span>
              <Button variant="outline" size="icon-sm" onClick={() => setMonthOffset((m) => m - 1)} aria-label="Oldingi oy">
                <ChevronLeft />
              </Button>
              <Button variant="outline" size="icon-sm" onClick={() => setMonthOffset((m) => m + 1)} aria-label="Keyingi oy">
                <ChevronRight />
              </Button>
            </div>
          }
        >
          <MonthGrid month={month} now={now} deadline={deadline} events={events} />
          <ul className="mt-4 space-y-2">
            {monthEvents.slice(0, 4).map((e) => (
              <li key={e.key}>
                <Link href={e.href ?? '/akm/reports'} className={cn('flex items-center gap-3 rounded-[10px] border-l-[3px] py-2 pr-3 pl-3 text-[13px] transition hover:brightness-[0.98]', EV_CHIP[e.tone])}>
                  <span className="w-12 shrink-0 text-[12px] font-medium text-muted-foreground tabular">{ddmm(e.date)}</span>
                  <span className="min-w-0 flex-1 truncate font-medium">{e.title}</span>
                  <span className="shrink-0 text-[12px] text-muted-foreground tabular">{hhmm(e.date)}</span>
                </Link>
              </li>
            ))}
            {monthEvents.length > 4 && <li className="px-1 text-[12px] font-medium text-muted-foreground">+{monthEvents.length - 4} ta voqea</li>}
            {monthEvents.length === 0 && <li className="rounded-[10px] border border-dashed px-3 py-3 text-center text-[13px] text-muted-foreground">Bu oyda voqea yo&apos;q</li>}
          </ul>
        </Section>

        {/* e'tibor talab qiladi */}
        <Section
          title="E'tibor talab qiladi"
          actions={
            <Button asChild variant="outline" size="sm">
              <Link href="/akm/reports">Hisobotlarim</Link>
            </Button>
          }
        >
          {prioTotal > 0 ? (
            <>
              <div className="flex flex-wrap items-end justify-between gap-x-4 gap-y-3">
                <div>
                  <div className="text-[28px] leading-none font-semibold tracking-[-0.02em] tabular">{prioTotal}</div>
                  <div className="mt-1 text-[13px] text-muted-foreground">bajarilishi kerak bo&apos;lgan ish</div>
                </div>
                <Legend
                  items={[
                    { label: `Yuqori ${prio.high}`, color: 'var(--color-error)' },
                    { label: `O'rta ${prio.mid}`, color: 'var(--series-3)' },
                    { label: `Past ${prio.low}`, color: 'var(--series-2)' },
                  ]}
                />
              </div>
              <div className="mt-3 flex h-2 gap-1 overflow-hidden rounded-full">
                {prio.high > 0 && <span className="h-full rounded-full bg-[var(--color-error)]" style={{ flexGrow: prio.high }} />}
                {prio.mid > 0 && <span className="h-full rounded-full bg-[var(--series-3)]" style={{ flexGrow: prio.mid }} />}
                {prio.low > 0 && <span className="h-full rounded-full bg-[var(--series-2)]" style={{ flexGrow: prio.low }} />}
              </div>
              <ul className="mt-5 space-y-2">
                {attention.slice(0, 5).map((it) => (
                  <li key={it.key}>
                    <Link href={it.href} className="group flex items-center gap-3 rounded-xl border bg-card px-3 py-2.5 transition-colors hover:bg-[var(--color-subtle)]">
                      <span className={cn('flex size-9 shrink-0 items-center justify-center rounded-full [&_svg]:size-4', TONE[it.tone])}>{it.icon}</span>
                      <span className="min-w-0 flex-1">
                        <span className="block truncate text-[14px] font-medium">{it.title}</span>
                        <span className="block truncate text-[12.5px] text-muted-foreground">{it.sub}</span>
                      </span>
                      <span className={cn('hidden h-[22px] shrink-0 items-center rounded-full px-2 text-[12px] font-medium sm:inline-flex', TONE[it.tone])}>{it.badge}</span>
                      <ChevronRight className="size-4 shrink-0 text-[var(--color-text-faint)] transition group-hover:translate-x-0.5 group-hover:text-foreground" />
                    </Link>
                  </li>
                ))}
              </ul>
              {attention.length > 5 && <div className="mt-2 px-1 text-[12px] text-muted-foreground">yana {attention.length - 5} ta ish — «Hisobotlarim» bo&apos;limida</div>}
            </>
          ) : (
            <div className="flex items-center gap-3 rounded-xl border border-[color-mix(in_oklab,var(--tone-green-fg),transparent_78%)] bg-[var(--tone-green-bg)] px-4 py-3 text-[14px] text-[var(--tone-green-fg)]">
              <CheckCircle2 className="size-5 shrink-0" /> Hozircha bajariladigan ish yo&apos;q — hammasi joyida.
            </div>
          )}
          {unread.length > 0 && (
            <Link href="/akm/notifications" className="mt-4 flex items-center gap-2 rounded-xl bg-[var(--color-subtle)] px-3 py-2.5 text-[13px] transition-colors hover:bg-secondary">
              <span className="size-2 shrink-0 rounded-full bg-[var(--brand)]" />
              <span className="min-w-0 flex-1 truncate">{unread.length} ta yangi bildirishnoma</span>
              <span className="shrink-0 font-medium text-[var(--color-primary-hex)]">Ko&apos;rish</span>
            </Link>
          )}
        </Section>
      </div>
    </div>
  );
}

/** Yashil/qizil o'zgarish pill (KpiCard'dagi bilan bir xil) */
function DeltaPill({ value }: { value: number }) {
  const flat = Math.abs(value) < 0.05;
  return (
    <span
      className={cn(
        'inline-flex h-[22px] items-center gap-1 rounded-full border px-1.5 text-[12px] font-semibold tabular',
        flat ? 'border-input bg-card text-muted-foreground' : value > 0 ? 'border-[color-mix(in_oklab,var(--tone-green-fg),transparent_75%)] bg-[var(--tone-green-bg)] text-[var(--tone-green-fg)]' : 'border-[color-mix(in_oklab,var(--tone-rose-fg),transparent_75%)] bg-[var(--tone-rose-bg)] text-[var(--tone-rose-fg)]',
      )}
    >
      {flat ? <Minus className="size-3" /> : value > 0 ? <ArrowUp className="size-3" strokeWidth={2.5} /> : <ArrowDown className="size-3" strokeWidth={2.5} />}
      {fmtNum(Math.abs(value), 1)} ball
    </span>
  );
}

function RankChange({ delta, prev }: { delta: number | null; prev?: string }) {
  if (delta === null) return <>viloyat AKMlari orasida</>;
  if (delta === 0) return <>{prev ? `${prev} dagidek` : "o'zgarmadi"}</>;
  return (
    <span className={cn('inline-flex items-center gap-1', delta > 0 ? 'text-[var(--tone-green-fg)]' : 'text-[var(--tone-rose-fg)]')}>
      {delta > 0 ? <ArrowUp className="size-3.5" /> : <ArrowDown className="size-3.5" />}
      {Math.abs(delta)} pog&apos;ona {prev ? <span className="text-muted-foreground">· {prev}</span> : null}
    </span>
  );
}

/** Oylik mini-taqvim (Trendora Calendar): bugun — chegara, muddat — ko'k doira, voqealar — nuqta */
function MonthGrid({ month, now, deadline, events }: { month: Date; now: Date; deadline: Date | null; events: CalEvent[] }) {
  const first = new Date(month.getFullYear(), month.getMonth(), 1);
  const start = new Date(first.getFullYear(), first.getMonth(), 1 - ((first.getDay() + 6) % 7));
  const days = Array.from({ length: 42 }, (_, i) => new Date(start.getFullYear(), start.getMonth(), start.getDate() + i));
  // oxirgi hafta butunlay keyingi oyga tegishli bo'lsa — ko'rsatilmaydi
  const visible = days.slice(35).every((d) => d.getMonth() !== month.getMonth()) ? days.slice(0, 35) : days;
  return (
    <div className="grid grid-cols-7 gap-y-1 text-center">
      {WEEK.map((w) => (
        <span key={w} className="pb-1.5 text-[12px] font-medium text-[var(--color-text-faint)]">
          {w}
        </span>
      ))}
      {visible.map((d) => {
        const inMonth = d.getMonth() === month.getMonth();
        const isToday = sameDay(d, now);
        const isDeadline = Boolean(deadline && sameDay(d, deadline));
        const dayEv = events.filter((e) => sameDay(e.date, d)).sort((a, b) => EV_RANK[a.tone] - EV_RANK[b.tone]);
        return (
          <div key={d.toISOString()} className="flex flex-col items-center gap-0.5" title={dayEv.map((e) => e.title).join(', ') || undefined}>
            <span
              className={cn(
                'flex size-8 items-center justify-center rounded-full text-[13px] tabular sm:size-9',
                !inMonth && 'text-[var(--color-text-faint)] opacity-50',
                isToday && !isDeadline && 'border border-[var(--color-primary-ghost)] font-semibold text-[var(--color-primary-hex)]',
                isDeadline && 'bg-primary font-semibold text-white',
              )}
            >
              {d.getDate()}
            </span>
            <span className={cn('size-1 rounded-full', dayEv.length && !isDeadline ? EV_DOT[dayEv[0].tone] : 'bg-transparent')} />
          </div>
        );
      })}
    </div>
  );
}
