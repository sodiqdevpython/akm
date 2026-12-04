'use client';

// B2. Hisobot e'lonlari (Trendora Planner): KPI kartalar, holat bo'yicha segmentli tablar, ro'yxat qatorlari
// (holat, progress, muddat, amallar menyusi), oylik kalendar (ochilish va muddat sanalari) va jadval ko'rinishi.

import { useMemo, useState, type ReactNode } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import {
  Activity,
  Archive,
  CalendarDays,
  ChevronLeft,
  ChevronRight,
  Copy,
  FilePen,
  FileStack,
  Inbox,
  List,
  Megaphone,
  MoreHorizontal,
  Pencil,
  Plus,
  Rows3,
  Search,
  Send,
  Trash2,
  Users,
} from 'lucide-react';
import { toast } from 'sonner';
import { KpiCard } from '@/components/common/KpiCard';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Popover, PopoverContent, PopoverTrigger } from '@/components/ui/popover';
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuSeparator, DropdownMenuTrigger } from '@/components/ui/dropdown-menu';
import { PageHeader } from '@/components/common/PageHeader';
import { FilterTabs } from '@/components/common/FilterTabs';
import { ConfirmDialog } from '@/components/report/dialogs';
import { campaignsApi } from '@/services/api';
import { DataTable, type Column } from '@/components/common/DataTable';
import { EmptyState, PageSkeleton } from '@/components/common/states';
import { Bar } from '@/components/common/visual';
import { useCampaigns, useNow, useRegions, useSimulatedLoading, useSource } from '@/services/hooks';
import { campaignSubs } from '@/services/campaignStats';
import { deadlineInfo, fmtDate, fmtDateTime, fmtNum, fmtTime } from '@/lib/format';
import { periodShort, periodTitle } from '@/lib/periods';
import { cn } from '@/lib/utils';
import type { Campaign } from '@/types';
import { CampaignStatus, CAMPAIGN_STATUS as STATUS } from '@/components/common/CampaignStatus';

type Row = { c: Campaign; total: number; sent: number; orgs: number };
type View = 'list' | 'calendar' | 'table';
type Filter = 'all' | Campaign['status'];

const STATUS_RANK: Record<Campaign['status'], number> = { published: 0, draft: 1, closed: 2 };
const MONTHS = ['Yanvar', 'Fevral', 'Mart', 'Aprel', 'May', 'Iyun', 'Iyul', 'Avgust', 'Sentabr', 'Oktabr', 'Noyabr', 'Dekabr'];
const WEEK = ['Du', 'Se', 'Ch', 'Pa', 'Ju', 'Sh', 'Ya'];
const WEEK_LONG = ['Dushanba', 'Seshanba', 'Chorshanba', 'Payshanba', 'Juma', 'Shanba', 'Yakshanba'];

/** Toshkent vaqti bo'yicha sana kaliti (YYYY-MM-DD) */
const TZ_MS = 5 * 3600_000;
const dayKey = (iso: string | number) => new Date((typeof iso === 'number' ? iso : new Date(iso).getTime()) + TZ_MS).toISOString().slice(0, 10);

/** Muddat yorlig'i rangi (Tailwind uchun statik) */
function deadlineTone(c: Campaign, tone: 'ok' | 'soon' | 'overdue') {
  if (c.status !== 'published') return 'bg-[var(--tone-slate-bg)] text-[var(--tone-slate-fg)]';
  return tone === 'overdue' ? 'bg-[var(--tone-rose-bg)] text-[var(--tone-rose-fg)]' : tone === 'soon' ? 'bg-[var(--tone-amber-bg)] text-[var(--tone-amber-fg)]' : 'bg-[var(--tone-green-bg)] text-[var(--tone-green-fg)]';
}

export default function CampaignsPage() {
  const loading = useSimulatedLoading();
  const router = useRouter();
  const src = useSource();
  const campaigns = useCampaigns();
  const regions = useRegions();
  const now = useNow(60_000);
  const [view, setView] = useState<View>('list');
  const [filter, setFilter] = useState<Filter>('all');
  const [q, setQ] = useState('');
  const [deleting, setDeleting] = useState<Campaign | null>(null);

  const rows = useMemo<Row[]>(
    () =>
      campaigns.map((c) => {
        const subs = campaignSubs(src, c);
        const sent = subs.filter((s) => ['submitted', 'in_review', 'accepted'].includes(s.status)).length;
        return { c, total: subs.length, sent, orgs: new Set(subs.map((s) => s.orgId)).size };
      }),
    [campaigns, src],
  );

  const audienceLabel = (c: Campaign) => {
    if (c.audience.orgIds?.length) return `${c.audience.orgIds.length} ta tashkilot`;
    const lv = c.audience.levels.map((l) => (l === 'region' ? 'viloyat' : 'tuman')).join(' + ');
    if (c.audience.regionIds?.length) return `${lv} · ${c.audience.regionIds.map((r) => regions.find((x) => x.id === r)?.shortName).join(', ')}`;
    return `Barcha (${lv})`;
  };

  const columns: Column<Row>[] = [
    { key: 'title', header: 'Nomi', cell: (r) => <span className="font-medium">{r.c.title}</span>, sort: (r) => r.c.title, exportValue: (r) => r.c.title },
    { key: 'period', header: 'Davr', cell: (r) => periodShort(r.c.period), sort: (r) => r.c.period, exportValue: (r) => r.c.period },
    { key: 'forms', header: 'Shakllar', align: 'right', cell: (r) => r.c.templateIds.length, exportValue: (r) => r.c.templateIds.length },
    { key: 'aud', header: 'Qamrov', cell: (r) => <span className="text-[13px]">{audienceLabel(r.c)} · {r.orgs}</span>, exportValue: (r) => audienceLabel(r.c), hideBelow: 'lg' },
    { key: 'deadline', header: 'Muddat', cell: (r) => <span className="text-[13px] tabular">{fmtDateTime(r.c.deadline)}</span>, sort: (r) => r.c.deadline, exportValue: (r) => fmtDateTime(r.c.deadline) },
    { key: 'status', header: 'Holat', cell: (r) => <CampaignStatus status={r.c.status} />, sort: (r) => r.c.status, exportValue: (r) => STATUS[r.c.status].label },
    {
      key: 'progress',
      header: 'Progress',
      cell: (r) => (
        <div className="flex min-w-32 items-center gap-2.5">
          <Bar value={r.total ? r.sent / r.total : 0} tone="auto" />
          <span className="w-16 shrink-0 text-right text-[13px] text-muted-foreground tabular">
            {r.sent}/{r.total}
          </span>
        </div>
      ),
      sort: (r) => (r.total ? r.sent / r.total : 0),
      exportValue: (r) => `${r.sent}/${r.total}`,
      hideBelow: 'md',
    },
  ];

  const active = rows.filter((r) => r.c.status === 'published');
  const activePct = Math.round((active.reduce((a, r) => a + r.sent, 0) / Math.max(1, active.reduce((a, r) => a + r.total, 0))) * 100);
  const counts: Record<Filter, number> = {
    all: rows.length,
    published: active.length,
    draft: rows.filter((r) => r.c.status === 'draft').length,
    closed: rows.filter((r) => r.c.status === 'closed').length,
  };

  const shown = useMemo(() => {
    const needle = q.trim().toLowerCase();
    return rows
      .filter((r) => (filter === 'all' || r.c.status === filter) && (!needle || `${r.c.title} ${r.c.period} ${periodTitle(r.c.period)}`.toLowerCase().includes(needle)))
      .sort((a, b) => STATUS_RANK[a.c.status] - STATUS_RANK[b.c.status] || b.c.deadline.localeCompare(a.c.deadline));
  }, [rows, filter, q]);

  const newButton = (
    <Button asChild>
      <Link href="/manager/campaigns/new">
        <Plus /> Yangi hisobot yuborish
      </Link>
    </Button>
  );

  return (
    <div className="space-y-6">
      <PageHeader
        title="Barcha hisobot yuborishlar"
        description="Hisobot yuborish — davr, shakllar, qamrov va muddatni belgilaydi. Yuboringach AKMlarga hisobotlar yaratiladi."
        className="mb-0"
        actions={
          <>
            <FilterTabs
              value={view}
              onValueChange={setView}
              label="Ko'rinish"
              itemClassName="px-2.5"
              options={[
                { value: 'list', ariaLabel: "Ro'yxat", label: <ViewLabel icon={<List />} text="Ro'yxat" /> },
                { value: 'calendar', ariaLabel: 'Kalendar', label: <ViewLabel icon={<CalendarDays />} text="Kalendar" /> },
                { value: 'table', ariaLabel: 'Jadval', label: <ViewLabel icon={<Rows3 />} text="Jadval" /> },
              ]}
            />
            {newButton}
          </>
        }
      />

      <div className="grid grid-cols-2 gap-3 sm:gap-4 xl:grid-cols-4">
        <KpiCard label="Faol hisobot yuborishlar" value={counts.published} sub="hisobot yig'ilmoqda" icon={<Megaphone />} onClick={() => setFilter('published')} />
        <KpiCard label="Qoralamalar" value={counts.draft} sub="hali yuborilmagan" icon={<FilePen />} onClick={() => setFilter('draft')} />
        <KpiCard label="Yopilgan" value={counts.closed} sub="arxivda" icon={<Archive />} onClick={() => setFilter('closed')} />
        <KpiCard label="Faol hisobot yuborishlar bo'yicha" value={`${activePct}%`} sub="shakllar yuborilgan" icon={<Send />} accent="green" progress={activePct / 100} />
      </div>

      <div className="flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
        <div className="-mx-1 overflow-x-auto px-1">
          <FilterTabs
            value={filter}
            onValueChange={setFilter}
            label="Holat bo'yicha"
            options={(
              [
                ['all', 'Barchasi'],
                ['published', 'Faol'],
                ['draft', 'Qoralama'],
                ['closed', 'Yopilgan'],
              ] as const
            ).map(([v, l]) => ({ value: v, label: l, count: counts[v], countClassName: 'bg-[var(--chart-grid)]' }))}
          />
        </div>
        {view !== 'table' && (
          <div className="relative w-full md:w-72">
            <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground" />
            <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Hisobot yuborish yoki davr bo'yicha qidirish…" className="pl-9" aria-label="Qidirish" />
          </div>
        )}
      </div>

      {view === 'table' ? (
        <DataTable rows={shown} columns={columns} rowKey={(r) => r.c.id} loading={loading} onRowClick={(r) => router.push(`/manager/campaigns/${r.c.id}`)} searchText={(r) => `${r.c.title} ${r.c.period}`} exportName="elonlar" />
      ) : loading ? (
        <PageSkeleton rows={1} />
      ) : rows.length === 0 ? (
        <EmptyState icon={<Megaphone />} title="Hali hisobot yuborish yo'q" description="Birinchi hisobot yuborishni yarating." action={newButton} />
      ) : view === 'calendar' ? (
        <CampaignCalendar rows={shown} now={now} />
      ) : shown.length === 0 ? (
        <EmptyState icon={<Search />} title="Mos hisobot yuborish topilmadi" description="Qidiruv so'zini yoki holat filtrini o'zgartiring." />
      ) : (
        <div className="space-y-2.5">
          {/* sarlavha qatori */}
          <div className="hidden h-10 grid-cols-[32px_minmax(0,1fr)_150px_120px_130px_36px] items-center gap-4 rounded-[10px] border bg-secondary px-4 text-[13px] font-medium text-muted-foreground lg:grid xl:grid-cols-[32px_minmax(0,1fr)_110px_230px_130px_140px_36px]">
            <span>#</span>
            <span>Hisobot yuborish</span>
            <span className="hidden xl:block">Qamrov</span>
            <span>Progress</span>
            <span>Holat</span>
            <span>Muddat</span>
            <span />
          </div>
          <ul className="space-y-2.5">
            {shown.map((r, i) => (
              <CampaignRow key={r.c.id} index={i + 1} row={r} audience={audienceLabel(r.c)} now={now} onOpen={() => router.push(`/manager/campaigns/${r.c.id}`)} onDelete={() => setDeleting(r.c)} />
            ))}
          </ul>
        </div>
      )}

      <ConfirmDialog
        open={Boolean(deleting)}
        onOpenChange={(o) => !o && setDeleting(null)}
        title="Qoralamani o'chirish"
        description={deleting ? `«${deleting.title}» qoralamasi butunlay o'chiriladi. Bu amalni bekor qilib bo'lmaydi.` : undefined}
        confirm="O'chirish"
        confirmIcon={<Trash2 />}
        destructive
        onConfirm={async () => {
          await campaignsApi.remove(deleting!.id);
          toast.success("Qoralama o'chirildi");
        }}
      />
    </div>
  );
}

function CampaignRow({ row, index, audience, now, onOpen, onDelete }: { row: Row; index: number; audience: string; now: Date; onOpen: () => void; onDelete: () => void }) {
  const { c, total, sent, orgs } = row;
  const pct = total ? sent / total : 0;
  const dl = deadlineInfo(c.deadline, now);
  // e'lon qilingan, lekin ochilish sanasi hali kelmagan — AKMlar yubora olmaydi
  const scheduled = c.status === 'published' && new Date(c.opensAt) > now;
  const dlText = c.status === 'closed' ? 'yopilgan' : c.status === 'draft' ? 'qoralama' : scheduled ? `${fmtDate(c.opensAt)} da ochiladi` : dl.overdue ? "muddat o'tgan" : dl.days ? `${dl.days} kun qoldi` : `${dl.hours} soat qoldi`;
  return (
    <li
      onClick={onOpen}
      className="group grid cursor-pointer grid-cols-[minmax(0,1fr)_auto] items-center gap-x-4 gap-y-3 rounded-2xl border bg-card px-4 py-3.5 shadow-[var(--shadow-xs)] transition hover:border-[var(--color-primary-ghost)] hover:shadow-[var(--shadow-card)] lg:grid-cols-[32px_minmax(0,1fr)_150px_120px_130px_36px] xl:grid-cols-[32px_minmax(0,1fr)_110px_230px_130px_140px_36px]"
    >
      <span className="hidden text-[14px] text-muted-foreground tabular lg:block">{index}</span>

      <div className="flex min-w-0 items-center gap-3">
        <span
          className={cn(
            'hidden size-10 shrink-0 items-center justify-center rounded-xl sm:flex [&_svg]:size-[18px]',
            c.status === 'published' ? 'bg-[var(--color-primary-soft)] text-[var(--color-primary-hex)]' : c.status === 'draft' ? 'bg-[var(--tone-slate-bg)] text-[var(--tone-slate-fg)]' : 'bg-[var(--tone-violet-bg)] text-[var(--tone-violet-fg)]',
          )}
        >
          {c.status === 'published' ? <Megaphone /> : c.status === 'draft' ? <FilePen /> : <Archive />}
        </span>
        <div className="min-w-0">
          <Link href={`/manager/campaigns/${c.id}`} onClick={(e) => e.stopPropagation()} className="block truncate text-[14px] font-medium hover:text-[var(--color-primary-hex)]">
            {c.title}
          </Link>
          <div className="flex min-w-0 items-center gap-2 text-[13px] text-muted-foreground">
            <span className="shrink-0">{periodShort(c.period)}</span>
            <span className="text-[var(--color-text-faint)]">·</span>
            <span className="inline-flex shrink-0 items-center gap-1">
              <FileStack className="size-3.5" /> {c.templateIds.length} shakl
            </span>
            <span className="truncate xl:hidden">· {c.status === 'draft' ? audience : `${orgs} AKM`}</span>
          </div>
        </div>
      </div>

      <span className="hidden min-w-0 items-center gap-1.5 truncate text-[13px] text-muted-foreground xl:flex" title={audience}>
        <Users className="size-3.5 shrink-0" />
        <span className="truncate">{c.status === 'draft' ? audience : `${orgs} AKM`}</span>
      </span>

      {/* progress — mobil: pastki qatorda butun kenglikda */}
      <div className="col-span-2 row-start-2 min-w-0 lg:col-span-1 lg:row-start-auto">
        {c.status === 'draft' ? (
          <span className="text-[13px] text-[var(--color-text-faint)]">Yuborilmagan</span>
        ) : (
          <div className="flex items-center gap-2.5">
            <Bar value={pct} tone="auto" className="min-w-0 flex-1" />
            <span className="shrink-0 text-right text-[13px] whitespace-nowrap tabular" title={`${sent}/${total} shakl yuborilgan`}>
              <span className="font-semibold">{fmtNum(pct * 100, 0)}%</span>
              <span className="text-muted-foreground lg:hidden xl:inline"> · {sent}/{total}</span>
            </span>
          </div>
        )}
      </div>

      <span className="hidden lg:flex lg:flex-col lg:items-start lg:gap-1">
        <CampaignStatus status={c.status} />
        {scheduled && <ScheduledBadge />}
      </span>

      <div className="flex items-center justify-end gap-2 lg:contents">
        <div className="min-w-0 text-right lg:text-left">
          <div className="hidden text-[14px] tabular sm:block">{fmtDate(c.deadline)}</div>
          {/* yopilgan/qoralama — keng ekranda "Holat" ustuni bilan takrorlanmasin */}
          <span className={cn('inline-flex h-[22px] items-center rounded-full px-2 text-[12px] font-medium whitespace-nowrap', scheduled ? 'bg-[var(--tone-blue-bg)] text-[var(--tone-blue-fg)]' : deadlineTone(c, dl.tone), c.status !== 'published' && 'lg:hidden')}>{dlText}</span>
        </div>
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button variant="ghost" size="icon-sm" aria-label="Amallar" onClick={(e) => e.stopPropagation()} className="text-muted-foreground max-sm:size-10">
              <MoreHorizontal />
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end" className="w-56" onClick={(e) => e.stopPropagation()}>
            <DropdownMenuItem asChild>
              <Link href={`/manager/campaigns/${c.id}`}>
                <Activity /> {c.status === 'draft' ? 'Ochish' : 'Monitoring'}
              </Link>
            </DropdownMenuItem>
            {c.status !== 'draft' && (
              <DropdownMenuItem asChild>
                <Link href="/manager/inbox">
                  <Inbox /> Kelgan hisobotlar
                </Link>
              </DropdownMenuItem>
            )}
            {c.status === 'draft' && (
              <DropdownMenuItem asChild>
                <Link href={`/manager/campaigns/new?edit=${c.id}`}>
                  <Pencil /> Tahrirlash
                </Link>
              </DropdownMenuItem>
            )}
            <DropdownMenuItem asChild>
              <Link href={`/manager/campaigns/new?from=${c.id}`} title="Shu sozlamalar bilan yangi hisobot yuborish (davrni tanlang)">
                <Copy /> Nusxa olish
              </Link>
            </DropdownMenuItem>
            {c.status === 'draft' && (
              <DropdownMenuItem variant="destructive" onSelect={onDelete}>
                <Trash2 /> O&apos;chirish
              </DropdownMenuItem>
            )}
            <DropdownMenuSeparator />
            <dl className="grid grid-cols-[auto_1fr] gap-x-2 gap-y-0.5 px-2 py-1.5 text-[12px] text-muted-foreground">
              <dt>Ochiladi</dt>
              <dd className="text-right text-foreground tabular">{fmtDateTime(c.opensAt)}</dd>
              <dt>Muddat</dt>
              <dd className="text-right text-foreground tabular">{fmtDateTime(c.deadline)}</dd>
            </dl>
          </DropdownMenuContent>
        </DropdownMenu>
      </div>
    </li>
  );
}

function ViewLabel({ icon, text }: { icon: ReactNode; text: string }) {
  return (
    <>
      {icon} <span className="hidden sm:inline">{text}</span>
    </>
  );
}

function ScheduledBadge() {
  return (
    <span className="inline-flex h-[22px] items-center gap-1.5 rounded-full bg-[var(--tone-blue-bg)] px-2 text-[12px] font-medium whitespace-nowrap text-[var(--tone-blue-fg)]" title="Ochilish sanasi hali kelmagan — AKMlar hozircha yubora olmaydi">
      <CalendarDays className="size-3" /> Rejalashtirilgan
    </span>
  );
}

/* ───────────── oylik kalendar ───────────── */

type CalEvent = { id: string; campaignId: string; kind: 'open' | 'deadline' | 'extension'; title: string; time: string };

const EVENT_CLS: Record<CalEvent['kind'], string> = {
  deadline: 'border-l-[var(--series-2)] bg-[var(--color-primary-soft)] text-[var(--color-primary-hex)]',
  extension: 'border-l-[var(--series-1)] bg-[var(--tone-violet-bg)] text-[var(--tone-violet-fg)]',
  open: 'border-l-[var(--series-3)] bg-[var(--tone-amber-bg)] text-[var(--tone-amber-fg)]',
};
const EVENT_DOT: Record<CalEvent['kind'], string> = {
  deadline: 'bg-[var(--series-2)]',
  extension: 'bg-[var(--series-1)]',
  open: 'bg-[var(--series-3)]',
};
const EVENT_LABEL: Record<CalEvent['kind'], string> = { deadline: 'Muddat', extension: 'Uzaytirilgan muddat', open: 'Ochiladi' };

function CampaignCalendar({ rows, now }: { rows: Row[]; now: Date }) {
  const todayKey = dayKey(now.getTime());
  const [ym, setYm] = useState(() => ({ y: Number(todayKey.slice(0, 4)), m: Number(todayKey.slice(5, 7)) - 1 }));

  const events = useMemo(() => {
    const m = new Map<string, CalEvent[]>();
    const add = (iso: string, e: Omit<CalEvent, 'time'>) => {
      const k = dayKey(iso);
      const list = m.get(k) ?? [];
      list.push({ ...e, time: fmtTime(iso) });
      m.set(k, list);
    };
    for (const { c } of rows) {
      add(c.opensAt, { id: `${c.id}-o`, campaignId: c.id, kind: 'open', title: c.title });
      add(c.deadline, { id: `${c.id}-d`, campaignId: c.id, kind: 'deadline', title: c.title });
      c.extensions.forEach((x, i) => {
        if (x.orgId === null) add(x.deadline, { id: `${c.id}-x${i}`, campaignId: c.id, kind: 'extension', title: c.title });
      });
    }
    return m;
  }, [rows]);

  const first = new Date(Date.UTC(ym.y, ym.m, 1));
  const lead = (first.getUTCDay() + 6) % 7;
  const daysInMonth = new Date(Date.UTC(ym.y, ym.m + 1, 0)).getUTCDate();
  const weeks = Math.ceil((lead + daysInMonth) / 7);
  const cells = Array.from({ length: weeks * 7 }, (_, i) => {
    const d = new Date(Date.UTC(ym.y, ym.m, 1 - lead + i));
    const key = d.toISOString().slice(0, 10);
    return { key, day: d.getUTCDate(), inMonth: d.getUTCMonth() === ym.m, weekday: i % 7 };
  });
  const monthEvents = cells.filter((c) => c.inMonth).reduce((a, c) => a + (events.get(c.key)?.length ?? 0), 0);
  const shift = (n: number) => setYm(({ y, m }) => ({ y: m + n < 0 ? y - 1 : m + n > 11 ? y + 1 : y, m: (m + n + 12) % 12 }));

  return (
    <section className="min-w-0 overflow-hidden rounded-2xl border bg-card shadow-[var(--shadow-card)]">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b px-5 py-3.5">
        <div className="flex items-center gap-3">
          <span className="flex size-9 items-center justify-center rounded-[10px] border border-input bg-card text-muted-foreground shadow-[var(--shadow-xs)]">
            <CalendarDays className="size-4" />
          </span>
          <div>
            <h2 className="text-[18px] leading-6 font-semibold tracking-[-0.01em]">
              {MONTHS[ym.m]} {ym.y}
            </h2>
            <div className="text-[13px] text-muted-foreground">{monthEvents ? `${monthEvents} ta sana` : "Bu oyda sana yo'q"}</div>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <Button variant="outline" size="sm" onClick={() => setYm({ y: Number(todayKey.slice(0, 4)), m: Number(todayKey.slice(5, 7)) - 1 })}>
            Bugun
          </Button>
          <Button variant="outline" size="icon-sm" onClick={() => shift(-1)} aria-label="Oldingi oy">
            <ChevronLeft />
          </Button>
          <Button variant="outline" size="icon-sm" onClick={() => shift(1)} aria-label="Keyingi oy">
            <ChevronRight />
          </Button>
        </div>
      </div>

      <div className="grid grid-cols-7 border-b bg-secondary text-[12.5px] font-medium text-muted-foreground">
        {WEEK.map((w, i) => (
          <span key={w} className="px-2 py-2.5 text-right sm:px-3" title={WEEK_LONG[i]}>
            {w}
          </span>
        ))}
      </div>
      <div className="grid grid-cols-7">
        {cells.map((cell) => {
          const list = events.get(cell.key) ?? [];
          const isToday = cell.key === todayKey;
          const weekend = cell.weekday >= 5;
          return (
            <div
              key={cell.key}
              className={cn(
                'min-h-[68px] min-w-0 border-r border-b p-1.5 last:border-r-0 sm:min-h-[118px] sm:p-2 [&:nth-child(7n)]:border-r-0',
                (!cell.inMonth || weekend) && 'bg-[var(--color-subtle)]',
              )}
            >
              <div className="flex justify-end">
                <span
                  className={cn(
                    'inline-flex size-6 items-center justify-center rounded-[6px] text-[13px] tabular',
                    isToday ? 'brand-grad font-semibold text-white' : cell.inMonth ? 'text-foreground' : 'text-[var(--color-text-faint)]',
                  )}
                >
                  {cell.day}
                </span>
              </div>
              {list.length > 0 && (
                <>
                  {/* mobil: rangli nuqtalar — bosilganda ro'yxat */}
                  <DayPopover day={cell.day} dateKey={cell.key} list={list}>
                    <button type="button" className="mt-1 flex w-full flex-wrap justify-end gap-1 py-1 sm:hidden" aria-label={`${cell.day}: ${list.length} ta sana`}>
                      {list.map((e) => (
                        <span key={e.id} className={cn('size-1.5 rounded-full', EVENT_DOT[e.kind])} />
                      ))}
                    </button>
                  </DayPopover>
                  <div className={cn('mt-1 hidden space-y-1 sm:block', !cell.inMonth && 'opacity-60')}>
                    {list.slice(0, 2).map((e) => (
                      <EventChip key={e.id} e={e} />
                    ))}
                    {list.length > 2 && (
                      <DayPopover day={cell.day} dateKey={cell.key} list={list}>
                        <button type="button" className="px-0.5 text-[11.5px] font-medium text-foreground hover:text-[var(--color-primary-hex)]">
                          +{list.length - 2} ta
                        </button>
                      </DayPopover>
                    )}
                  </div>
                </>
              )}
            </div>
          );
        })}
      </div>

      <div className="flex flex-wrap items-center gap-x-5 gap-y-2 border-t px-5 py-3 text-[13px] text-muted-foreground">
        {(['open', 'deadline', 'extension'] as const).map((k) => (
          <span key={k} className="inline-flex items-center gap-1.5">
            <span className={cn('size-2.5 rounded-[3px]', EVENT_DOT[k])} /> {EVENT_LABEL[k]}
          </span>
        ))}
      </div>
    </section>
  );
}

function DayPopover({ day, dateKey, list, children }: { day: number; dateKey: string; list: CalEvent[]; children: ReactNode }) {
  return (
    <Popover>
      <PopoverTrigger asChild>{children}</PopoverTrigger>
      <PopoverContent className="w-72 p-3" align="end">
        <div className="mb-2 text-[13px] font-semibold">
          {day}-{MONTHS[Number(dateKey.slice(5, 7)) - 1].toLowerCase()}
        </div>
        <div className="space-y-1.5">
          {list.map((e) => (
            <EventChip key={e.id} e={e} wide />
          ))}
        </div>
      </PopoverContent>
    </Popover>
  );
}

function EventChip({ e, wide }: { e: CalEvent; wide?: boolean }) {
  return (
    <Link
      href={`/manager/campaigns/${e.campaignId}`}
      title={`${EVENT_LABEL[e.kind]} · ${e.time} — ${e.title}`}
      className={cn('block truncate rounded-[4px] border-l-2 px-1.5 py-1 text-[11.5px] leading-tight font-medium transition hover:brightness-95', EVENT_CLS[e.kind], wide && 'px-2 py-1.5 text-[12.5px]')}
    >
      <span className="opacity-80">{wide ? `${EVENT_LABEL[e.kind]} · ${e.time}` : e.time}</span> {wide ? <span className="block truncate">{e.title}</span> : e.title}
    </Link>
  );
}
