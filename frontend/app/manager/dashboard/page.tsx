'use client';

// B1. Boshqaruvchi bosh sahifasi (Trendora Dashboard): sarlavha va amallar, 4 ta KPI, hisobotlar oqimi grafigi,
// "Bugun nima qilish kerak", hududlar bo'yicha topshirish, issiqlik xaritasi, oxirgi kelgan hisobotlar,
// shakllar holati va eng ko'p buziladigan qoidalar.

import { useMemo, useState } from 'react';
import dynamic from 'next/dynamic';
import Link from 'next/link';
import {
  Activity,
  ArrowRight,
  ArrowUp,
  Award,
  BarChart3,
  BellRing,
  Clock,
  Inbox,
  Megaphone,
  MessageSquareText,
  Plus,
  RotateCcw,
  Send,
  Sparkles,
  UserCog,
} from 'lucide-react';
import type { Severity, SubmissionStatus } from '@/types';
import { cn } from '@/lib/utils';
import { Button } from '@/components/ui/button';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip';
import { PageHeader, Section } from '@/components/common/PageHeader';
import { KpiCard } from '@/components/common/KpiCard';
import { Bar, Callout, NextSteps, OrgAvatar, type StepItem } from '@/components/common/visual';
import { EmptyState, PageSkeleton, ProgressLine } from '@/components/common/states';
import { ScoreBadge, SeverityIcon, STATUS_DOT, StatusBadge } from '@/components/common/badges';
import { CampaignStatus } from '@/components/common/CampaignStatus';
import { Legend } from '@/components/charts/chart-kit';
import { ChartSkeleton } from '@/components/charts/ChartSkeleton';
import type { FlowPoint } from './FlowChart';
import { useActiveCampaign, useCampaignResults, useNow, useOrgs, useRegions, useSource } from '@/services/hooks';
import { useDb } from '@/services/store';
import { campaignSubs, campaignSummary, laggingOrgs, regionProgress, topRules } from '@/services/campaignStats';
import { subScore } from '@/services/evaluation';
import type { SubmissionRecord } from '@/services/mock/world';
import { deadlineInfo, fmtDateTime, fmtNum, fmtRelative } from '@/lib/format';
import { periodTitle } from '@/lib/periods';
import { useT } from '@/lib/i18n/react';

// recharts og'ir — grafik alohida bo'lakda, sahifa chizilgandan keyin yuklanadi
const FlowChart = dynamic(() => import('./FlowChart').then((m) => m.FlowChart), { ssr: false, loading: () => <ChartSkeleton /> });

const WEEKDAYS = ['yakshanba', 'dushanba', 'seshanba', 'chorshanba', 'payshanba', 'juma', 'shanba'];
const MONTHS = ['yanvar', 'fevral', 'mart', 'aprel', 'may', 'iyun', 'iyul', 'avgust', 'sentabr', 'oktabr', 'noyabr', 'dekabr'];
const WEEK_SHORT = ['Du', 'Se', 'Ch', 'Pa', 'Ju', 'Sh', 'Ya'];
const STATUS_ORDER: SubmissionStatus[] = ['accepted', 'in_review', 'submitted', 'returned', 'draft', 'not_started', 'missed'];
const SENT = new Set<SubmissionStatus>(['submitted', 'in_review', 'accepted']);

/** Toshkent vaqti (UTC+5, yozgi vaqt yo'q) bo'yicha sana kaliti */
const TZ_MS = 5 * 3600_000;
const DAY_MS = 86_400_000;
const dayKey = (t: number) => new Date(t + TZ_MS).toISOString().slice(0, 10);
const dayLabel = (key: string) => `${key.slice(8, 10)}.${key.slice(5, 7)}`;

/** Grafik o'qi uchun "chiroyli" yuqori chegara — 4 ta teng butun qadamga bo'linadi */
function niceMax(v: number) {
  const raw = Math.max(1, v / 4);
  const p = 10 ** Math.floor(Math.log10(raw));
  const n = raw / p;
  const step = (n <= 1 ? 1 : n <= 2 ? 2 : n <= 2.5 && p >= 10 ? 2.5 : n <= 5 ? 5 : 10) * p;
  return step * 4;
}

/** Issiqlik xaritasi intensivligi (0 — bo'sh, 1..5 — ko'k darajalar) — Tailwind uchun statik */
const HEAT = [
  'bg-[var(--chart-grid)]',
  'bg-[var(--series-2)]/15',
  'bg-[var(--series-2)]/30',
  'bg-[var(--series-2)]/50',
  'bg-[var(--series-2)]/75',
  'bg-[var(--series-2)]',
];
const heatLevel = (v: number) => (v <= 0 ? 0 : v < 0.2 ? 1 : v < 0.4 ? 2 : v < 0.6 ? 3 : v < 0.8 ? 4 : 5);

const FLOW_SERIES = [
  { key: 'sub', label: 'Yuborilgan', color: 'var(--series-1)' },
  { key: 'acc', label: 'Qabul qilingan', color: 'var(--series-4)' },
  { key: 'ret', label: 'Qaytarilgan', color: 'var(--series-3)' },
] as const;


/** E'lon davomida kunlik voqealar: yuborish, qabul qilish, qaytarish (holat tarixidan) */
function buildFlow(subs: SubmissionRecord[], opensAt: string, deadline: string, now: Date, cumulative: boolean) {
  const start = new Date(opensAt).getTime();
  const dl = new Date(deadline).getTime();
  const nowT = now.getTime();
  const counts = new Map<string, { sub: number; acc: number; ret: number }>();
  let last = start;
  for (const s of subs)
    for (const e of s.history) {
      const k = e.to === 'submitted' ? 'sub' : e.to === 'accepted' ? 'acc' : e.to === 'returned' ? 'ret' : null;
      if (!k) continue;
      const t = new Date(e.at).getTime();
      last = Math.max(last, t);
      const dk = dayKey(t);
      const c = counts.get(dk) ?? { sub: 0, acc: 0, ret: 0 };
      c[k]++;
      counts.set(dk, c);
    }
  // muddat hali kelmagan bo'lsa — muddatgacha (kelajak kunlar bo'sh), aks holda oxirgi voqeagacha
  let end = nowT < dl ? dl : Math.max(dl, Math.min(nowT, last));
  let from = start;
  if (end - from > 44 * DAY_MS) from = end - 44 * DAY_MS;
  if (end < from) end = from;
  const todayKey = dayKey(nowT);
  const pts: FlowPoint[] = [];
  const run = { sub: 0, acc: 0, ret: 0 };
  for (let t = from; dayKey(t) <= dayKey(end); t += DAY_MS) {
    const key = dayKey(t);
    const future = key > todayKey;
    const c = counts.get(key) ?? { sub: 0, acc: 0, ret: 0 };
    run.sub += c.sub;
    run.acc += c.acc;
    run.ret += c.ret;
    const v = cumulative ? run : c;
    const d = new Date(`${key}T12:00:00+05:00`);
    pts.push({
      key,
      label: dayLabel(key),
      full: `${d.getUTCDate()}-${MONTHS[d.getUTCMonth()]}, ${WEEKDAYS[d.getUTCDay()]}`,
      sub: future ? null : v.sub,
      acc: future ? null : v.acc,
      ret: future ? null : v.ret,
      hl: null,
    });
  }
  const yMax = niceMax(Math.max(1, ...pts.map((p) => Math.max(p.sub ?? 0, p.acc ?? 0, p.ret ?? 0))) * 1.1);
  const today = pts.find((p) => p.key === todayKey);
  if (today) today.hl = yMax;
  return { pts, yMax, todayLabel: today?.label, deadlineLabel: pts.find((p) => p.key === dayKey(dl))?.label, today: counts.get(todayKey) };
}


export default function ManagerDashboard() {
  const t = useT();
  const src = useSource();
  const campaign = useActiveCampaign();
  const orgs = useOrgs();
  const regions = useRegions();
  const now = useNow(60_000);
  const moderation = useDb((s) => s.moderation);
  const { results, ready, progress } = useCampaignResults(campaign?.id);
  const subs = useMemo(() => campaignSubs(src, campaign), [src, campaign]);
  const summary = useMemo(() => campaignSummary(results, subs), [results, subs]);
  const regionsP = useMemo(() => regionProgress(regions, orgs, subs), [regions, orgs, subs]);
  const rules = useMemo(() => (ready ? topRules(src, subs) : []), [ready, src, subs]);
  const latest = useMemo(
    () => subs.filter((s) => s.submittedAt).sort((a, b) => (b.submittedAt ?? '').localeCompare(a.submittedAt ?? '')).slice(0, 8),
    [subs],
  );
  const byOrg = useMemo(() => new Map(orgs.map((o) => [o.id, o])), [orgs]);

  const [flowMode, setFlowMode] = useState<'daily' | 'cumulative'>('daily');
  const [segMetric, setSegMetric] = useState<'sent' | 'accepted'>('sent');
  const [heatMode, setHeatMode] = useState<'region' | 'time'>('region');

  const flow = useMemo(() => (campaign ? buildFlow(subs, campaign.opensAt, campaign.deadline, now, flowMode === 'cumulative') : null), [campaign, subs, now, flowMode]);

  const codes = useMemo(
    () => (campaign ? campaign.templateIds.map((x) => src.template(x.templateId)?.code).filter((c): c is string => Boolean(c)) : []),
    [campaign, src],
  );

  // hudud × shakl: yuborilgan ulush; hafta kuni × soat: yuborishlar soni
  const heat = useMemo(() => {
    if (heatMode === 'region') {
      const rows = regions.map((r) => {
        const cells = codes.map((code) => {
          const list = subs.filter((s) => byOrg.get(s.orgId)?.regionId === r.id && src.template(s.templateId)?.code === code);
          const sent = list.filter((s) => SENT.has(s.status)).length;
          return { v: list.length ? sent / list.length : 0, level: 0, empty: list.length === 0, tip: `${r.shortName} · ${code}: ${sent}/${list.length} yuborilgan (${list.length ? Math.round((sent / list.length) * 100) : 0}%)` };
        });
        return { label: r.shortName, cells };
      });
      // ranglar kuzatilgan oraliq bo'yicha cho'ziladi (ko'p hududlar 80–100% atrofida bo'lganda farq ko'rinsin)
      const vals = rows.flatMap((r) => r.cells.filter((c) => !c.empty).map((c) => c.v));
      const lo = Math.min(...vals);
      const hi = Math.max(...vals);
      for (const r of rows) for (const c of r.cells) c.level = c.empty ? 0 : hi > lo ? 1 + Math.min(4, Math.floor(((c.v - lo) / (hi - lo)) * 5)) : 5;
      return { cols: codes, rows };
    }
    const grid = WEEK_SHORT.map(() => Array.from({ length: 8 }, () => 0));
    for (const s of subs)
      for (const e of s.history) {
        if (e.to !== 'submitted') continue;
        const d = new Date(new Date(e.at).getTime() + TZ_MS);
        grid[(d.getUTCDay() + 6) % 7][Math.floor(d.getUTCHours() / 3)]++;
      }
    const max = Math.max(1, ...grid.flat());
    const cols = Array.from({ length: 8 }, (_, i) => `${String(i * 3).padStart(2, '0')}`);
    return {
      cols,
      rows: WEEK_SHORT.map((w, wi) => ({
        label: w,
        cells: grid[wi].map((n, hi) => ({ v: n / max, level: heatLevel(n / max), empty: n === 0, tip: `${w}, ${cols[hi]}:00–${String(hi * 3 + 3).padStart(2, '0')}:00 — ${n} ta yuborish` })),
      })),
    };
  }, [heatMode, regions, codes, subs, byOrg, src]);

  if (!campaign)
    return (
      <EmptyState
        className="mt-6"
        icon={<Megaphone />}
        title="Faol hisobot yuborish yo'q"
        description="Hisobot yig'ishni boshlash uchun yangi hisobot yuborish yarating: davr, shakllar, qamrov va muddatni tanlang."
        action={
          <Button asChild>
            <Link href="/manager/campaigns/new">
              <Plus /> Yangi hisobot yuborish
            </Link>
          </Button>
        }
      />
    );
  if (!ready && results.size === 0) return <PageSkeleton />;

  const dl = deadlineInfo(campaign.deadline, now);
  const sentPct = summary.subsTotal ? summary.subsSent / summary.subsTotal : 0;
  const queue = subs.filter((s) => s.status === 'submitted' || s.status === 'in_review').sort((a, b) => (a.submittedAt ?? '').localeCompare(b.submittedAt ?? ''));
  const oldest = queue[0];
  // shu brauzerda (taqdimotda) 24 soat ichida yuborilgan/qayta yuborilgan — "Yangi keldi" bandi bilan birinchi ko'rsatiladi
  const fresh = queue
    .filter((s) => s.versions.length > 0 && s.submittedAt && now.getTime() - new Date(s.submittedAt).getTime() < 24 * 3_600_000)
    .sort((a, b) => (b.submittedAt ?? '').localeCompare(a.submittedAt ?? ''));
  const newest = fresh[0];
  const justifyPending = subs.filter((s) => s.justifications.some((j) => j.status === 'pending'));
  const modPending = moderation.filter((m) => m.status === 'pending');
  // "to'liq yubormagan" — KPI (To'liq yuborgan n/N) bilan bir xil: kamida bitta shakli yuborilmagan (qaytarilganlar ham)
  const lagging = laggingOrgs(results);
  const statusCounts = STATUS_ORDER.map((st) => ({ st, n: subs.filter((s) => s.status === st).length })).filter((x) => x.n > 0);
  const maxRuleOrgs = Math.max(1, ...rules.map((r) => r.orgs));
  const segRows = [...regionsP]
    .map((r) => ({ ...r, v: segMetric === 'sent' ? r.pct : r.total ? r.accepted / r.total : 0 }))
    .sort((a, b) => b.v - a.v);

  const steps: StepItem[] = [
    ...(newest
      ? [
          {
            key: 'fresh',
            icon: <Sparkles />,
            tone: 'green' as const,
            title: `${newest.returnCount ? 'Qayta yuborildi' : 'Yangi keldi'}: ${byOrg.get(newest.orgId)?.shortName ?? ''} · ${src.template(newest.templateId)?.code ?? ''}`,
            description: fresh.length > 1 ? `Yana ${fresh.length - 1} ta yangi hisobot — ko'rib chiqishni boshlang` : `${src.template(newest.templateId)?.title ?? ''} — ko'rib chiqishni boshlang`,
            href: `/manager/review/${newest.id}`,
            meta: newest.submittedAt ? fmtRelative(newest.submittedAt, now) : undefined,
          },
        ]
      : []),
    ...(queue.length
      ? [
          {
            key: 'queue',
            icon: <Inbox />,
            tone: 'blue' as const,
            title: `${queue.length} ta hisobot ko'rib chiqishni kutmoqda`,
            description: oldest ? `Eng eskisi: ${byOrg.get(oldest.orgId)?.shortName ?? ''} · ${src.template(oldest.templateId)?.code ?? ''}` : undefined,
            href: '/manager/inbox',
            meta: oldest?.submittedAt ? fmtRelative(oldest.submittedAt, now) : undefined,
          },
        ]
      : []),
    ...(justifyPending.length
      ? [
          {
            key: 'justify',
            icon: <MessageSquareText />,
            tone: 'violet' as const,
            title: `${justifyPending.length} ta hisobotda asoslash izohi qaror kutmoqda`,
            description: "Ogohlantirishlar bo'yicha AKM izohlarini qabul qiling yoki rad eting",
            href: '/manager/inbox?tab=justify',
          },
        ]
      : []),
    ...(modPending.length
      ? [
          {
            key: 'moderation',
            icon: <UserCog />,
            tone: 'amber' as const,
            title: `${modPending.length} ta profil o'zgarishi moderatsiyada`,
            description: `${modPending
              .slice(0, 3)
              .map((m) => byOrg.get(m.orgId)?.shortName)
              .filter(Boolean)
              .join(', ')}${modPending.length > 3 ? '…' : ''}`,
            href: '/manager/organizations?tab=moderation',
          },
        ]
      : []),
    ...(lagging.length && campaign.status === 'published'
      ? [
          {
            key: 'remind',
            icon: <BellRing />,
            tone: dl.overdue ? ('rose' as const) : ('sky' as const),
            title: `${lagging.length} ta AKM hali to'liq yubormagan — eslatma yuboring`,
            description: dl.overdue ? "Muddat o'tgan: monitoringda tanlab eslatma yuboring yoki muddatni uzaytiring" : `Muddatgacha ${dl.label}`,
            href: `/manager/campaigns/${campaign.id}`,
            meta: dl.overdue ? "muddat o'tgan" : `${dl.days} kun`,
          },
        ]
      : []),
  ];

  const todaySent = flow?.today?.sub ?? 0;

  return (
    <div className="space-y-6">
      <PageHeader
        className="mb-0"
        eyebrow={`${WEEKDAYS[now.getDay()]}, ${now.getDate()}-${MONTHS[now.getMonth()]} · Boshqaruvchi paneli`}
        title={campaign.title}
        description={
          <span className="flex flex-wrap items-center gap-x-2 gap-y-1">
            <CampaignStatus status={campaign.status} />
            <span>
              {periodTitle(campaign.period)} · muddat <span className="font-medium text-foreground tabular">{fmtDateTime(campaign.deadline)}</span>
              {campaign.status === 'published' && (
                <span className={cn(dl.tone === 'overdue' && 'text-[var(--tone-rose-fg)]', dl.tone === 'soon' && 'text-[var(--tone-amber-fg)]')}> · {dl.overdue ? "muddat o'tgan" : dl.label}</span>
              )}
              {campaign.extensions.length > 0 && ` · ${campaign.extensions.length} ta uzaytirish`}
            </span>
          </span>
        }
        actions={
          <>
            <Button asChild variant="outline">
              <Link href={`/manager/campaigns/${campaign.id}`}>
                <Activity /> Monitoring
              </Link>
            </Button>
            <Button asChild>
              <Link href="/manager/inbox">
                <Inbox /> Kelgan hisobotlar
                {summary.awaitingReview > 0 && <span className="ml-0.5 rounded-full bg-white/20 px-1.5 text-[12px] tabular">{summary.awaitingReview}</span>}
              </Link>
            </Button>
          </>
        }
      />
      {!ready && <ProgressLine value={progress} />}

      <div className="grid grid-cols-2 gap-3 sm:gap-4 xl:grid-cols-4">
        <KpiCard
          label="To'liq yuborgan"
          value={`${summary.fullySent}/${summary.orgs}`}
          icon={<Send />}
          accent="green"
          progress={summary.orgs ? summary.fullySent / summary.orgs : 0}
          sub={`${summary.subsSent}/${summary.subsTotal} shakl yuborilgan`}
          href={`/manager/campaigns/${campaign.id}`}
        />
        <KpiCard
          label="Ko'rib chiqilmoqda"
          value={summary.awaitingReview}
          icon={<Clock />}
          sub={oldest?.submittedAt ? `eng eskisi ${fmtRelative(oldest.submittedAt, now)}` : "navbat bo'sh"}
          href="/manager/inbox"
        />
        <KpiCard label="Qaytarilgan" value={summary.returned} icon={<RotateCcw />} sub={`muddati o'tgan: ${summary.missed}`} href="/manager/inbox?tab=returned" />
        <KpiCard
          label="O'rtacha ball"
          value={summary.avgScore !== null ? fmtNum(summary.avgScore, 1) : '—'}
          icon={<Award />}
          sub={summary.onTimePct !== null ? `o'z vaqtida yuborilgan: ${fmtNum(summary.onTimePct, 0)}%` : 'hali baholanmagan'}
          info="Ball baholangan tashkilotlar yakuniy ballarining o'rtachasi. O'z vaqtida — yuborilgan shakllardan muddatgacha kelganlari ulushi."
        />
      </div>

      <div className="grid gap-5 xl:grid-cols-3">
        {/* hisobotlar oqimi */}
        <Section
          className="xl:col-span-2"
          title="Hisobotlar oqimi"
          actions={
            <>
              <Select value={flowMode} onValueChange={(v) => setFlowMode(v as typeof flowMode)}>
                <SelectTrigger size="sm" className="w-[128px]" aria-label="Grafik turi">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="daily">Kunlik</SelectItem>
                  <SelectItem value="cumulative">Jamlangan</SelectItem>
                </SelectContent>
              </Select>
              <Tooltip>
                <TooltipTrigger asChild>
                  <Button asChild variant="outline" size="icon-sm" aria-label="Statistika">
                    <Link href="/manager/statistics">
                      <BarChart3 />
                    </Link>
                  </Button>
                </TooltipTrigger>
                <TooltipContent>Batafsil statistika</TooltipContent>
              </Tooltip>
            </>
          }
        >
          <div className="flex flex-wrap items-end justify-between gap-x-6 gap-y-3">
            <div className="flex flex-wrap items-center gap-x-2.5 gap-y-1">
              <span className="text-[28px] leading-none font-semibold tracking-[-0.02em] tabular">{summary.subsSent}</span>
              {todaySent > 0 && (
                <span className="inline-flex h-[22px] items-center gap-1 rounded-full border border-[color-mix(in_oklab,var(--tone-green-fg),transparent_70%)] bg-[var(--tone-green-bg)] px-1.5 text-[12px] font-semibold text-[var(--tone-green-fg)] tabular">
                  <ArrowUp className="size-3" strokeWidth={2.5} />+{todaySent} bugun
                </span>
              )}
              <span className="text-[14px] text-muted-foreground">
                / {summary.subsTotal} ta shakl yuborildi ({fmtNum(sentPct * 100, 0)}%)
              </span>
            </div>
            <Legend items={FLOW_SERIES.map((s) => ({ label: s.label, color: s.color }))} />
          </div>
          <div className="mt-5 h-[260px] sm:h-[300px]">
            {flow && (
              <FlowChart flow={flow} series={FLOW_SERIES} />
            )}
          </div>
          {flow?.todayLabel && <div className="mt-2 text-right text-[12px] text-[var(--color-text-faint)]">Ajratilgan ustun — bugun ({flow.todayLabel})</div>}
        </Section>

        {/* bugun nima qilish kerak */}
        <Section
          title="Bugun nima qilish kerak"
          description="Muhimligi bo'yicha tartiblangan"
          actions={
            steps.length > 0 ? (
              <span className="inline-flex h-[22px] items-center rounded-full bg-[var(--color-primary-soft)] px-2 text-[12px] font-semibold text-[var(--color-primary-hex)] tabular">{steps.length}</span>
            ) : undefined
          }
        >
          <NextSteps items={steps} empty="Navbat bo'sh — barcha hisobotlar ko'rib chiqilgan, so'rovlar yo'q." />
          <div className="mt-4 rounded-xl border bg-[var(--color-subtle)] p-3.5">
            <div className="flex items-center justify-between gap-2 text-[13px]">
              <span className="font-medium">Umumiy topshirish</span>
              <span className="text-muted-foreground tabular">
                <b className="font-semibold text-foreground">{fmtNum(sentPct * 100, 0)}%</b> · {summary.subsSent}/{summary.subsTotal}
              </span>
            </div>
            <Bar value={sentPct} tone="auto" className="mt-2" />
          </div>
        </Section>
      </div>

      <div className="grid gap-5 xl:grid-cols-5">
        {/* hududlar segmentatsiyasi */}
        <Section
          className="xl:col-span-2"
          title="Hududlar bo'yicha topshirish"
          actions={
            <Select value={segMetric} onValueChange={(v) => setSegMetric(v as typeof segMetric)}>
              <SelectTrigger size="sm" className="w-[150px]" aria-label="Ko'rsatkich">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="sent">Yuborilgan</SelectItem>
                <SelectItem value="accepted">Qabul qilingan</SelectItem>
              </SelectContent>
            </Select>
          }
        >
          <ul className="space-y-3">
            {segRows.map((r) => (
              <li key={r.region.id} title={`${r.sent}/${r.total} yuborilgan, ${r.accepted} qabul qilingan`}>
                <div className="mb-1.5 flex items-baseline justify-between gap-2 text-[14px]">
                  <span className="truncate">{r.region.shortName}</span>
                  <span className="shrink-0 text-[13px] text-muted-foreground tabular">
                    <span className="text-[var(--color-text-faint)]">{segMetric === 'sent' ? r.sent : r.accepted}/{r.total}</span> · {fmtNum(r.v * 100, 0)}%
                  </span>
                </div>
                <Bar value={r.v} tone="auto" />
              </li>
            ))}
          </ul>
        </Section>

        {/* issiqlik xaritasi */}
        <Section
          className="flex flex-col xl:col-span-3"
          bodyClassName="flex flex-1 flex-col"
          title={heatMode === 'region' ? 'Hudud × shakl: yuborilgan ulush' : 'Yuborish vaqti: hafta kuni × soat'}
          actions={
            <Select value={heatMode} onValueChange={(v) => setHeatMode(v as typeof heatMode)}>
              <SelectTrigger size="sm" className="w-[150px]" aria-label="Issiqlik xaritasi">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="region">Hudud × shakl</SelectItem>
                <SelectItem value="time">Kun × soat</SelectItem>
              </SelectContent>
            </Select>
          }
        >
          <div className="overflow-x-auto">
            <div className="grid min-w-[340px] gap-1.5" style={{ gridTemplateColumns: `minmax(64px, 96px) repeat(${heat.cols.length}, minmax(0, 1fr))` }}>
              <span />
              {heat.cols.map((c) => (
                <span key={c} className={cn('truncate text-center text-[11.5px] text-muted-foreground', heatMode === 'region' && 'font-mono font-semibold')}>
                  {c}
                </span>
              ))}
              {heat.rows.map((row) => (
                <HeatRow key={row.label} label={row.label} cells={row.cells} />
              ))}
            </div>
          </div>
          <div className="mt-auto flex flex-wrap items-center justify-between gap-3 pt-4 text-[12px] text-muted-foreground">
            <span>{heatMode === 'region' ? "Katak — hududdagi shu shakl bo'yicha yuborilgan ulush (rang — eng pastdan eng yuqorigacha)" : 'Katak — 3 soatlik oraliqdagi yuborishlar soni (Toshkent vaqti)'}</span>
            <span className="flex items-center gap-1.5">
              kam
              {HEAT.map((cls, i) => (
                <span key={i} className={cn('size-3 rounded-[3px]', cls)} />
              ))}
              ko&apos;p
            </span>
          </div>
        </Section>
      </div>

      <div className="grid gap-5 xl:grid-cols-5">
        {/* oxirgi kelgan hisobotlar */}
        <Section
          className="xl:col-span-3"
          title="Oxirgi kelgan hisobotlar"
          bodyClassName="p-0"
          actions={
            <Button variant="outline" size="sm" asChild>
              <Link href="/manager/inbox">
                Barchasi <ArrowRight />
              </Link>
            </Button>
          }
        >
          {latest.length === 0 ? (
            <EmptyState title="Hali hisobot kelmagan" icon={<Inbox />} className="m-5" />
          ) : (
            <div className="px-4 pt-4 pb-2">
              <div className="grid h-10 grid-cols-[minmax(0,1fr)_auto] items-center gap-3 rounded-[10px] border bg-secondary px-3.5 text-[13px] font-medium text-muted-foreground sm:grid-cols-[minmax(0,1fr)_56px_128px_52px] md:grid-cols-[minmax(0,1fr)_56px_128px_52px_104px]">
                <span>Tashkilot</span>
                <span className="hidden sm:block">Shakl</span>
                <span>Holat</span>
                <span className="hidden text-right sm:block">Ball</span>
                <span className="hidden text-right md:block">Vaqt</span>
              </div>
              <ul>
                {latest.map((s) => {
                  const tpl = src.template(s.templateId);
                  const o = byOrg.get(s.orgId);
                  const region = regions.find((r) => r.id === o?.regionId)?.shortName;
                  return (
                    <li key={s.id} className="border-b last:border-b-0">
                      <Link
                        href={`/manager/review/${s.id}`}
                        className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-3 rounded-[10px] px-3.5 py-3 transition-colors hover:bg-secondary/60 sm:grid-cols-[minmax(0,1fr)_56px_128px_52px] md:grid-cols-[minmax(0,1fr)_56px_128px_52px_104px]"
                      >
                        <span className="flex min-w-0 items-center gap-3">
                          <OrgAvatar name={o?.name ?? '?'} />
                          <span className="min-w-0">
                            <span className="block truncate text-[14px] font-medium">{o?.shortName}</span>
                            <span className="block truncate text-[12.5px] text-muted-foreground">
                              <span className="font-mono sm:hidden">{tpl?.code} · </span>
                              {region}
                              {s.lateDays ? <span className="text-[var(--tone-rose-fg)]"> · {s.lateDays} kun kechikkan</span> : null}
                            </span>
                          </span>
                        </span>
                        <span className="hidden sm:block">
                          <span className="rounded-md bg-[var(--tone-slate-bg)] px-1.5 py-0.5 font-mono text-[11.5px] font-semibold text-[var(--tone-slate-fg)]">{tpl?.code}</span>
                        </span>
                        <span>
                          <StatusBadge status={s.status} />
                        </span>
                        <span className="hidden text-right sm:block">
                          <ScoreBadge score={subScore(src, s)} />
                        </span>
                        <span className="hidden truncate text-right text-[13px] text-muted-foreground md:block">{fmtRelative(s.submittedAt!, now)}</span>
                      </Link>
                    </li>
                  );
                })}
              </ul>
            </div>
          )}
        </Section>

        {/* shakllar holati */}
        <Section className="xl:col-span-2" title="Shakllar holati" description={`Jami ${summary.subsTotal} ta shakl`}>
          <div className="flex h-3 gap-0.5 overflow-hidden rounded-full">
            {statusCounts.map(({ st, n }) => (
              <div key={st} className={cn('h-full first:rounded-l-full last:rounded-r-full', STATUS_DOT[st])} style={{ width: `${(n / Math.max(1, summary.subsTotal)) * 100}%` }} title={`${t(`status.${st}`)}: ${n}`} />
            ))}
          </div>
          <ul className="mt-5 space-y-1">
            {statusCounts.map(({ st, n }) => (
              <li key={st} className="flex items-center gap-3 rounded-[10px] px-2 py-2 text-[14px] hover:bg-secondary/60">
                <span className={cn('size-2.5 shrink-0 rounded-[3px]', STATUS_DOT[st])} />
                <span className="min-w-0 flex-1 truncate">{t(`status.${st}`)}</span>
                <span className="text-[13px] text-muted-foreground tabular">{fmtNum((n / Math.max(1, summary.subsTotal)) * 100, 0)}%</span>
                <span className="w-10 text-right font-semibold tabular">{n}</span>
              </li>
            ))}
          </ul>
        </Section>
      </div>

      <Section title="Eng ko'p buziladigan 10 ta qoida" description="Ko'p tashkilotda takrorlanadigan xato — shakldagi noaniqlik belgisi">
        {rules.length === 0 ? (
          <div className="text-sm text-muted-foreground">{ready ? "Topilma yo'q" : 'Hisoblanmoqda…'}</div>
        ) : (
          <>
            <ol className="grid gap-x-8 gap-y-4 lg:grid-cols-2">
              {rules.map((r, i) => (
                <li key={r.ruleId} className="flex min-w-0 items-start gap-3">
                  <span
                    className={cn(
                      'flex size-6 shrink-0 items-center justify-center rounded-full text-[11.5px] font-semibold tabular',
                      i < 3 ? 'bg-[var(--color-primary-soft)] text-[var(--color-primary-hex)]' : 'bg-secondary text-muted-foreground',
                    )}
                  >
                    {i + 1}
                  </span>
                  <div className="min-w-0 flex-1">
                    <div className="flex items-start gap-1.5">
                      <SeverityIcon severity={r.severity as Severity} className="mt-1" />
                      <span className="min-w-0 flex-1 truncate text-[14px]" title={r.message}>
                        {r.message}
                      </span>
                      <span className="shrink-0 text-[13px] tabular">
                        <b className="font-semibold">{r.orgs}</b> <span className="text-muted-foreground">AKM · {r.count} ta</span>
                      </span>
                    </div>
                    <div className="mt-1.5 flex items-center gap-2">
                      <span className="shrink-0 font-mono text-[11px] text-[var(--color-text-faint)]">{r.ruleId}</span>
                      <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-[var(--chart-grid)]">
                        <div className={cn('h-full rounded-full', r.severity === 'warning' ? 'bg-[#f4b342]' : 'bg-[#df1c41]')} style={{ width: `${(r.orgs / maxRuleOrgs) * 100}%` }} />
                      </div>
                    </div>
                  </div>
                </li>
              ))}
            </ol>
            <Callout tone="tip" className="mt-5">
              Qoidani konstruktorda aniqlashtirish yoki shakl izohini yangilash tavsiya etiladi.
            </Callout>
          </>
        )}
      </Section>
    </div>
  );
}

function HeatRow({ label, cells }: { label: string; cells: { level: number; empty: boolean; tip: string }[] }) {
  return (
    <>
      <span className="flex items-center truncate pr-1 text-[13px] text-muted-foreground" title={label}>
        {label}
      </span>
      {cells.map((c, i) => (
        <span key={i} title={c.tip} className={cn('h-7 rounded-[6px] transition hover:ring-2 xl:h-[34px] hover:ring-[var(--color-primary-ghost)]', HEAT[c.empty ? 0 : c.level])} />
      ))}
    </>
  );
}
