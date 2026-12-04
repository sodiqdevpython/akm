'use client';

// A2. "Hisobotlarim" (Trendora "Planner — List View"): KPI kartalar, tablar + ko'rinish almashtirgich,
// faol e'lonlar (muddat, umumiy progress, shakllar qatorlari), qaytarilgan / yuborilgan shakllar va arxiv jadvali.

import { useMemo, useState } from 'react';
import Link from 'next/link';
import { Archive, CalendarClock, CheckCircle2, Clock, FilePen, LayoutGrid, List, PenLine, RotateCcw, Send } from 'lucide-react';
import type { Campaign } from '@/types';
import { FilterTabs } from '@/components/common/FilterTabs';
import { Button } from '@/components/ui/button';
import { PageHeader, Section } from '@/components/common/PageHeader';
import { KpiCard } from '@/components/common/KpiCard';
import { Callout, ProgressRing } from '@/components/common/visual';
import { DataTable, type Column } from '@/components/common/DataTable';
import { EmptyState, PageSkeleton } from '@/components/common/states';
import { ScoreBadge, StatusBadge, TONE } from '@/components/common/badges';
import { FormTiles } from '@/components/report/FormTiles';
import { useAllOrgSubmissions, useCurrentOrg, useNow, useSource } from '@/services/hooks';
import { effectiveDeadline } from '@/services/api';
import { subScore } from '@/services/evaluation';
import { deadlineInfo, fmtDateTime } from '@/lib/format';
import { periodShort, periodTitle } from '@/lib/periods';
import { cn } from '@/lib/utils';
import type { SubmissionRecord } from '@/services/mock/world';

type Tab = 'active' | 'returned' | 'submitted' | 'archive';
type View = 'list' | 'grid';

const SENT = ['submitted', 'in_review', 'accepted'];
// shakllar tartibi kartada: avval amal talab qiladiganlari
const URGENCY: Record<SubmissionRecord['status'], number> = { returned: 0, draft: 1, not_started: 2, missed: 3, submitted: 4, in_review: 5, accepted: 6 };

export default function AkmReportsPage() {
  const org = useCurrentOrg();
  const src = useSource();
  const subs = useAllOrgSubmissions(org?.id);
  const now = useNow(60_000);
  const [tab, setTab] = useState<Tab>('active');
  const [view, setView] = useState<View>('list');

  const rows = useMemo(
    () =>
      subs
        .map((s) => {
          const c = src.campaign(s.campaignId)!;
          const t = src.template(s.templateId)!;
          return { s, c, t };
        })
        .filter((x) => x.c && x.t)
        .sort((a, b) => b.c.opensAt.localeCompare(a.c.opensAt) || a.t.code.localeCompare(b.t.code, 'uz', { numeric: true })),
    [subs, src],
  );

  const tabs: Record<Tab, typeof rows> = useMemo(
    () => ({
      active: rows.filter((r) => r.c.status === 'published' && ['not_started', 'draft'].includes(r.s.status)),
      returned: rows.filter((r) => r.s.status === 'returned'),
      submitted: rows.filter((r) => r.c.status === 'published' && SENT.includes(r.s.status)),
      archive: rows.filter((r) => r.c.status === 'closed'),
    }),
    [rows],
  );

  // faol (e'lon qilingan) e'lonlar: ochiq ishi borlari oldinda, keyin muddat bo'yicha
  const published = useMemo(() => {
    const map = new Map<string, { c: Campaign; subs: SubmissionRecord[] }>();
    for (const r of rows) {
      if (r.c.status !== 'published') continue;
      const g = map.get(r.c.id) ?? { c: r.c, subs: [] };
      g.subs.push(r.s);
      map.set(r.c.id, g);
    }
    const open = (g: { subs: SubmissionRecord[] }) => g.subs.some((s) => ['not_started', 'draft', 'returned'].includes(s.status));
    return [...map.values()].sort((a, b) => Number(open(b)) - Number(open(a)) || a.c.deadline.localeCompare(b.c.deadline));
  }, [rows]);

  const submittedGroups = useMemo(() => {
    const map = new Map<string, { c: Campaign; subs: SubmissionRecord[] }>();
    for (const r of tabs.submitted) {
      const g = map.get(r.c.id) ?? { c: r.c, subs: [] };
      g.subs.push(r.s);
      map.set(r.c.id, g);
    }
    return [...map.values()];
  }, [tabs.submitted]);

  const columns: Column<(typeof rows)[number]>[] = [
    {
      key: 'form',
      header: 'Shakl',
      cell: (r) => (
        <span className="flex min-w-0 items-center gap-3">
          <span className={cn('flex size-9 shrink-0 items-center justify-center rounded-full text-[12px] font-semibold tabular', TONE.slate)}>{r.t.code}</span>
          <span className="min-w-0">
            <span className="block truncate font-medium">{r.t.title}</span>
            <span className="block truncate text-[12.5px] text-muted-foreground md:hidden">{r.c.title}</span>
          </span>
        </span>
      ),
      sort: (r) => r.t.code,
      exportValue: (r) => `${r.t.code}. ${r.t.title}`,
    },
    {
      key: 'campaign',
      header: "Hisobot yuborish",
      cell: (r) => (
        <span className="block min-w-0">
          <span className="block truncate">{r.c.title}</span>
          {/* davr alohida ustunda (lg+) — bu yerda faqat tor ekranda */}
          <span className="block text-[12.5px] text-muted-foreground lg:hidden">{periodShort(r.c.period)}</span>
        </span>
      ),
      sort: (r) => r.c.opensAt,
      exportValue: (r) => r.c.title,
      hideBelow: 'md',
    },
    { key: 'period', header: 'Davr', cell: (r) => <span className="whitespace-nowrap tabular">{periodShort(r.c.period)}</span>, sort: (r) => r.c.period, exportValue: (r) => r.c.period, hideBelow: 'lg' },
    {
      key: 'deadline',
      header: 'Muddat',
      cell: (r) => <span className="whitespace-nowrap text-muted-foreground tabular">{fmtDateTime(effectiveDeadline(r.c, r.s.orgId))}</span>,
      sort: (r) => r.c.deadline,
      exportValue: (r) => fmtDateTime(r.c.deadline),
      hideBelow: 'sm',
    },
    { key: 'status', header: 'Holat', cell: (r) => <StatusBadge status={r.s.status} />, sort: (r) => r.s.status, exportValue: (r) => r.s.status },
    { key: 'score', header: 'Ball', align: 'right', cell: (r) => <ScoreBadge score={subScore(src, r.s)} />, sort: (r) => subScore(src, r.s), exportValue: (r) => subScore(src, r.s) ?? '' },
    { key: 'updated', header: "Oxirgi o'zgarish", cell: (r) => <span className="whitespace-nowrap text-muted-foreground tabular">{fmtDateTime(r.s.updatedAt)}</span>, sort: (r) => r.s.updatedAt, exportValue: (r) => fmtDateTime(r.s.updatedAt), hideBelow: '2xl' },
  ];

  if (!org) return <PageSkeleton />;

  // eng muhim ochiq shakl: qaytarilgan → qoralama → boshlanmagan
  const next =
    tabs.returned.find((r) => r.c.status === 'published') ?? tabs.active.find((r) => r.s.status === 'draft') ?? tabs.active.find((r) => r.s.status === 'not_started') ?? null;
  const openTotal = tabs.active.length + tabs.returned.length + tabs.submitted.length;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Hisobotlar ro'yxati"
        description="Faol hisobot yuborishlar bo'yicha shakllarni to'ldiring, qaytarilganlarini tuzating va yuborilganlar holatini kuzating."
        actions={
          next && (
            <Button asChild>
              <Link href={`/akm/reports/${next.s.id}`}>
                {next.s.status === 'returned' ? <RotateCcw /> : <PenLine />}
                {next.s.status === 'returned' ? `${next.t.code} ni tuzatish` : next.s.status === 'draft' ? `${next.t.code} ni davom ettirish` : `${next.t.code} ni to'ldirish`}
              </Link>
            </Button>
          )
        }
      />

      <div className="grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-4">
        <KpiCard label="To'ldirilishi kerak" value={tabs.active.length} sub="faol hisobot yuborishlarda" icon={<FilePen />} onClick={() => setTab('active')} />
        <KpiCard
          label="Qaytarilgan"
          value={tabs.returned.length}
          sub={tabs.returned.length ? 'tuzatish kerak' : "yo'q — a'lo"}
          icon={<RotateCcw />}
          accent="amber"
          tone={tabs.returned.length ? 'warn' : undefined}
          onClick={() => setTab('returned')}
        />
        <KpiCard
          label="Yuborilgan"
          value={tabs.submitted.length}
          sub="joriy davr"
          icon={<Send />}
          accent="green"
          progress={openTotal ? tabs.submitted.length / openTotal : null}
          onClick={() => setTab('submitted')}
        />
        <KpiCard label="Arxiv" value={tabs.archive.length} sub="yopilgan hisobot yuborishlar" icon={<Archive />} onClick={() => setTab('archive')} />
      </div>

      {tabs.returned.length > 0 && tab !== 'returned' && (
        <Callout
          tone="warning"
          icon={<RotateCcw />}
          title={`${tabs.returned.length} ta shakl boshqaruvchi tomonidan qaytarilgan`}
          action={
            <Button size="sm" variant="outline" onClick={() => setTab('returned')}>
              Ko&apos;rish
            </Button>
          }
        >
          Izohlarni o&apos;qing, belgilangan kataklarni tuzating va qayta yuboring.
        </Callout>
      )}

      <div className="flex min-w-0 items-end gap-3">
        <FilterTabs<Tab>
          variant="line"
          value={tab}
          onValueChange={setTab}
          label="Hisobotlar holati"
          className="min-w-0 flex-1 overflow-x-auto overflow-y-hidden"
          options={[
            { value: 'active', label: 'Faol', count: tabs.active.length },
            { value: 'returned', label: 'Qaytarilgan', count: tabs.returned.length, countClassName: cn(tabs.returned.length > 0 && 'bg-[var(--tone-amber-bg)] text-[var(--tone-amber-fg)]') },
            { value: 'submitted', label: 'Yuborilgan', count: tabs.submitted.length },
            { value: 'archive', label: 'Arxiv', count: tabs.archive.length },
          ]}
        />
        {/* arxivda ko'rinish almashtirgich kerak emas — joyi saqlanadi, tablar chizig'i sakramaydi */}
        <ViewToggle value={view} onChange={setView} hidden={tab === 'archive'} />
      </div>

      {tab === 'active' &&
        (published.length === 0 ? (
          <EmptyState title="Faol hisobot yuborish yo'q" description="Yangi hisobot yuborish chiqqanda shu yerda ko'rinadi. O'tgan hisobotlar — «Arxiv» bo'limida." icon={<CalendarClock />} />
        ) : (
          <div className="space-y-5">
            {published.map((g) => (
              <CampaignCard key={g.c.id} campaign={g.c} subs={g.subs} deadline={effectiveDeadline(g.c, org.id)} now={now} view={view} />
            ))}
          </div>
        ))}

      {tab === 'returned' &&
        (tabs.returned.length === 0 ? (
          <EmptyState title="Qaytarilgan hisobot yo'q" description="Boshqaruvchi qaytargan shakllar shu yerda izohlari bilan ko'rinadi." icon={<CheckCircle2 />} />
        ) : (
          <div className="space-y-4">
            <Callout tone="info" title="Qaytarilgan shaklni qanday tuzatish kerak?">
              Shaklni oching — boshqaruvchi izohlari yuqorida ko&apos;rsatiladi, izohli kataklar belgilangan. Tuzatgach «Yuborish» tugmasini bosing. Qayta yuborishda ball jarimasi qo&apos;llanadi.
            </Callout>
            <FormTiles subs={tabs.returned.map((r) => r.s)} showReturnNote view={view} meta={(s) => src.campaign(s.campaignId)?.title} />
          </div>
        ))}

      {tab === 'submitted' &&
        (submittedGroups.length === 0 ? (
          <EmptyState title="Yuborilgan hisobot yo'q" description="Joriy davrda yuborilgan shakllar va ularning ko'rib chiqilish holati shu yerda ko'rinadi." icon={<Send />} />
        ) : (
          <div className="space-y-5">
            {submittedGroups.map((g) => (
              <Section
                key={g.c.id}
                title={g.c.title}
                description={`${periodTitle(g.c.period)} · ${g.subs.length} ta shakl`}
                actions={
                  <span className={cn('inline-flex h-[22px] items-center gap-1.5 rounded-full px-2 text-[12px] font-medium', TONE.green)}>
                    <CheckCircle2 className="size-3" /> {g.subs.filter((s) => s.status === 'accepted').length} ta qabul qilingan
                  </span>
                }
              >
                <FormTiles subs={g.subs} view={view} meta={(s) => (s.submittedAt ? `Yuborilgan: ${fmtDateTime(s.submittedAt)}` : undefined)} />
              </Section>
            ))}
          </div>
        ))}

      {tab === 'archive' && (
        <Section title="Yopilgan hisobot yuborishlar arxivi" description="Faqat o'qish uchun. Qatorni bosib hisobotni oching yoki ro'yxatni Excel'ga yuklab oling.">
          <DataTable
            rows={tabs.archive}
            columns={columns}
            rowKey={(r) => r.s.id}
            rowHref={(r) => `/akm/reports/${r.s.id}`}
            searchText={(r) => `${r.t.code} ${r.t.title} ${r.c.title}`}
            exportName="hisobotlarim_archive"
            emptyTitle="Arxiv bo'sh"
            emptyDescription="Hisobot yuborishlar yopilgandan so'ng hisobotlar shu yerga o'tadi."
            initialSort={{ key: 'campaign', dir: 'desc' }}
            pageSize={20}
          />
        </Section>
      )}
    </div>
  );
}

/** Ro'yxat / kartalar ko'rinishi almashtirgichi */
function ViewToggle({ value, onChange, hidden }: { value: View; onChange: (v: View) => void; hidden?: boolean }) {
  return (
    <div className={cn('mb-1 hidden shrink-0 items-center gap-0.5 rounded-[10px] border border-input bg-card p-0.5 shadow-[var(--shadow-xs)] sm:inline-flex', hidden && 'invisible')} aria-hidden={hidden || undefined} role="group" aria-label="Ko'rinish">
      {(
        [
          ['list', <List key="l" />, "Ro'yxat"],
          ['grid', <LayoutGrid key="g" />, 'Kartalar'],
        ] as const
      ).map(([v, icon, label]) => (
        <button
          key={v}
          type="button"
          onClick={() => onChange(v)}
          tabIndex={hidden ? -1 : undefined}
          aria-pressed={value === v}
          title={label}
          className={cn(
            'inline-flex h-8 items-center gap-1.5 rounded-[8px] px-2.5 text-[13px] font-medium text-muted-foreground transition-colors duration-150 outline-none hover:text-foreground focus-visible:ring-3 focus-visible:ring-ring/30 [&_svg]:size-4',
            value === v && 'bg-secondary text-foreground',
          )}
        >
          {icon}
          <span className="hidden lg:inline">{label}</span>
        </button>
      ))}
    </div>
  );
}

/** Faol e'lon kartasi: sarlavha, davr, muddat, umumiy progress va shakllar */
function CampaignCard({ campaign, subs, deadline, now, view }: { campaign: Campaign; subs: SubmissionRecord[]; deadline: string; now: Date; view: View }) {
  const dl = deadlineInfo(deadline, now);
  const sent = subs.filter((s) => SENT.includes(s.status)).length;
  const returned = subs.filter((s) => s.status === 'returned').length;
  const todo = subs.filter((s) => s.status === 'not_started' || s.status === 'draft').length;
  const accepted = subs.filter((s) => s.status === 'accepted').length;
  const sorted = [...subs].sort((a, b) => URGENCY[a.status] - URGENCY[b.status]);
  const done = sent === subs.length;
  const chip = dl.overdue ? TONE.rose : dl.tone === 'soon' ? TONE.amber : TONE.blue;

  return (
    <section className="fade-in-up min-w-0 rounded-2xl border bg-card shadow-[var(--shadow-card)]">
      <div className="flex flex-col gap-4 border-b px-5 py-4 md:flex-row md:items-center">
        <div className="min-w-0 flex-1">
          <h2 className="text-[16px] leading-6 font-semibold tracking-[-0.01em]">{campaign.title}</h2>
          <div className="mt-0.5 text-[13px] text-muted-foreground">
            {periodTitle(campaign.period)} · ochilgan {fmtDateTime(campaign.opensAt)}
          </div>
          <div className="mt-2.5 flex flex-wrap items-center gap-2">
            {done ? (
              <span className={cn('inline-flex h-[22px] items-center gap-1.5 rounded-full px-2 text-[12px] font-medium', TONE.green)}>
                <CheckCircle2 className="size-3" /> Barcha shakllar yuborilgan
              </span>
            ) : (
              <span className={cn('inline-flex h-[22px] items-center gap-1.5 rounded-full px-2 text-[12px] font-medium tabular', chip)}>
                <Clock className="size-3" /> {dl.label}
              </span>
            )}
            <span className="inline-flex h-[22px] items-center gap-1.5 rounded-full border bg-card px-2 text-[12px] text-muted-foreground tabular">
              <CalendarClock className="size-3" /> muddat {fmtDateTime(deadline)}
            </span>
          </div>
        </div>
        <div className="flex items-center gap-5 md:border-l md:pl-5">
          <ProgressRing value={subs.length ? sent / subs.length : 0} size={64} stroke={6} tone={done ? 'good' : 'primary'} label={`${sent}/${subs.length}`} />
          <dl className="grid grid-cols-2 gap-x-5 gap-y-1 text-[13px]">
            <dt className="text-muted-foreground">To&apos;ldirish</dt>
            <dd className="text-right font-semibold tabular">{todo}</dd>
            <dt className="text-muted-foreground">Qaytarilgan</dt>
            <dd className={cn('text-right font-semibold tabular', returned > 0 && 'text-[var(--tone-amber-fg)]')}>{returned}</dd>
            <dt className="text-muted-foreground">Yuborilgan</dt>
            <dd className="text-right font-semibold tabular">{sent}</dd>
            <dt className="text-muted-foreground">Qabul qilingan</dt>
            <dd className="text-right font-semibold text-[var(--tone-green-fg)] tabular">{accepted}</dd>
          </dl>
        </div>
      </div>
      <div className="p-3 sm:p-5">
        <FormTiles subs={sorted} view={view} />
      </div>
    </section>
  );
}
