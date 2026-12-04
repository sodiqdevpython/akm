'use client';

// B5. Kelgan hisobotlar (Trendora jadvali): holat bo'yicha segmentli tablar, qidiruv, holat pilllari,
// avatarlar, nisbiy vaqt va qator amallari. Standart saralash: eng eskisi birinchi.

import { Suspense, useMemo, useState } from 'react';
import Link from 'next/link';
import { useRouter, useSearchParams } from 'next/navigation';
import { Activity, ArrowRight, CheckCheck, CheckCircle2, Clock, Eye, Hourglass, Info, MessageSquareText, MoreHorizontal, PencilRuler, Sparkles } from 'lucide-react';
import { toast } from 'sonner';
import { Button } from '@/components/ui/button';
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from '@/components/ui/dropdown-menu';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { PageHeader } from '@/components/common/PageHeader';
import { FilterTabs } from '@/components/common/FilterTabs';
import { ConfirmDialog } from '@/components/report/dialogs';
import { DataTable, type Column } from '@/components/common/DataTable';
import { OrgAvatar } from '@/components/common/visual';
import { PageSkeleton } from '@/components/common/states';
import { ScoreBadge, SeverityBadge, StatusBadge } from '@/components/common/badges';
import { useCampaigns, useNow, useOrgs, useRegions, useSimulatedLoading, useSource } from '@/services/hooks';
import { evaluate, subScore } from '@/services/evaluation';
import { campaignSubs } from '@/services/campaignStats';
import { isCleanForBulkAccept, reviewApi } from '@/services/api';
import { fmtDateTime, fmtRelative } from '@/lib/format';
import { cn } from '@/lib/utils';

type Tab = 'queue' | 'justify' | 'returned' | 'accepted';
const TABS: Tab[] = ['queue', 'justify', 'returned', 'accepted'];

export default function InboxPage() {
  return (
    <Suspense fallback={<PageSkeleton />}>
      <InboxView />
    </Suspense>
  );
}

/** Izoh qarorini kutayotgan hisobot — qabul qilinganlar kirmaydi (ularning bali yakuniy, qarorlar muzlatilgan) */
function awaitsJustification(r: { s: { status: string; justifications: { status: string }[] } }) {
  return r.s.status !== 'accepted' && r.s.status !== 'missed' && r.s.justifications.some((j) => j.status === 'pending');
}

/** Yaqinda (24 soat ichida) ilovada yuborilgan va qaror kutayotgan hisobot — "Yangi" belgisi (generator tarixi emas: versiyasi bor) */
const FRESH_MS = 24 * 3_600_000;
function isFresh(s: { status: string; submittedAt?: string; versions: unknown[] }, now: Date) {
  return (s.status === 'submitted' || s.status === 'in_review') && s.versions.length > 0 && !!s.submittedAt && now.getTime() - new Date(s.submittedAt).getTime() < FRESH_MS;
}

/** Navbatdagi kunlar soni bo'yicha rang: ≤2 kun — oddiy, 3–5 — sariq, >5 — qizil */
function ageTone(days: number) {
  return days > 5 ? 'bg-[var(--tone-rose-bg)] text-[var(--tone-rose-fg)]' : days > 2 ? 'bg-[var(--tone-amber-bg)] text-[var(--tone-amber-fg)]' : 'bg-[var(--tone-slate-bg)] text-[var(--tone-slate-fg)]';
}

function InboxView() {
  const loading = useSimulatedLoading(450);
  const router = useRouter();
  const params = useSearchParams();
  const src = useSource();
  const campaigns = useCampaigns();
  const orgs = useOrgs();
  const regions = useRegions();
  const now = useNow(60_000);
  const paramTab = params.get('tab') as Tab | null;
  const [tab, setTab] = useState<Tab>(paramTab && TABS.includes(paramTab) ? paramTab : 'queue');
  const [code, setCode] = useState('all');
  const [order, setOrder] = useState<'asc' | 'desc'>('asc');
  const [bulkOpen, setBulkOpen] = useState(false);
  // faol e'lonlar + yopilgan e'lonlardagi hali ko'rib chiqilmagan hisobotlar (sidebar hisoblagichi bilan bir xil)
  const active = useMemo(() => campaigns.filter((c) => c.status !== 'draft'), [campaigns]);

  const rows = useMemo(() => {
    const byOrg = new Map(orgs.map((o) => [o.id, o]));
    const pending = (s: { status: string; justifications: { status: string }[] }) => s.status === 'submitted' || s.status === 'in_review' || awaitsJustification({ s });
    return active.flatMap((c) =>
      campaignSubs(src, c)
        .filter((s) => ['submitted', 'in_review', 'returned', 'accepted'].includes(s.status) && (c.status === 'published' || pending(s)))
        .map((s) => {
          const o = byOrg.get(s.orgId)!;
          const t = src.template(s.templateId)!;
          return { s, c, o, t, region: regions.find((r) => r.id === o.regionId)?.shortName ?? '' };
        }),
    );
  }, [active, src, orgs, regions]);

  const withEval = (r: (typeof rows)[number]) => {
    const ev = evaluate(src, r.s.id);
    const f = ev?.findings ?? [];
    return {
      errors: f.filter((x) => x.severity === 'error' || x.severity === 'block').length,
      warnings: f.filter((x) => x.severity === 'warning').length,
      pendingJ: r.s.justifications.filter((j) => j.status === 'pending').length,
    };
  };

  const filtered = useMemo(() => {
    const base = code === 'all' ? rows : rows.filter((r) => r.t.code === code);
    if (tab === 'queue') return base.filter((r) => r.s.status === 'submitted' || r.s.status === 'in_review');
    if (tab === 'justify') return base.filter(awaitsJustification);
    if (tab === 'returned') return base.filter((r) => r.s.status === 'returned');
    return base.filter((r) => r.s.status === 'accepted');
  }, [rows, tab, code]);

  // ommaviy qabul: navbatdagi (joriy shakl filtri bo'yicha) xatosiz va kutilayotgan izohsiz hisobotlar
  const cleanIds = useMemo(() => (tab === 'queue' ? filtered.filter((r) => isCleanForBulkAccept(r.s)).map((r) => r.s.id) : []), [tab, filtered]);

  const counts = {
    queue: rows.filter((r) => r.s.status === 'submitted' || r.s.status === 'in_review').length,
    justify: rows.filter(awaitsJustification).length,
    returned: rows.filter((r) => r.s.status === 'returned').length,
    accepted: rows.filter((r) => r.s.status === 'accepted').length,
  };
  const waitingDays = (iso?: string) => (iso ? Math.max(0, Math.floor((now.getTime() - new Date(iso).getTime()) / 86_400_000)) : 0);

  const columns: Column<(typeof rows)[number]>[] = [
    {
      key: 'org',
      header: 'Tashkilot',
      cell: (r) => (
        <span className="flex min-w-0 items-center gap-2.5">
          <OrgAvatar name={r.o.name} />
          <span className="min-w-0">
            <span className="block max-w-[220px] truncate text-[14px] font-medium">{r.o.shortName}</span>
            <span className="block truncate text-[12.5px] text-muted-foreground">
              {/* mobilda "Shakl" va "Yuborilgan" ustunlari yashiriladi — qisqacha shu yerda */}
              <span className="font-mono font-semibold sm:hidden">{r.t.code} · </span>
              {r.region}
              {r.s.submittedAt && <span className="sm:hidden"> · {fmtRelative(r.s.submittedAt, now)}</span>}
            </span>
          </span>
        </span>
      ),
      sort: (r) => r.o.shortName,
      exportValue: (r) => r.o.name,
    },
    { key: 'region', header: 'Hudud', cell: (r) => <span className="text-xs">{r.region}</span>, sort: (r) => r.region, exportValue: (r) => r.region, className: 'hidden', headClassName: 'hidden' },
    {
      key: 'form',
      header: 'Shakl',
      cell: (r) => (
        <span className="flex min-w-0 items-center gap-2">
          <span className="shrink-0 rounded-md bg-[var(--tone-slate-bg)] px-1.5 py-0.5 font-mono text-[11.5px] font-semibold text-[var(--tone-slate-fg)]">{r.t.code}</span>
          <span className="hidden max-w-[180px] truncate text-[13px] text-muted-foreground 2xl:inline">{r.t.title}</span>
        </span>
      ),
      sort: (r) => r.t.code,
      exportValue: (r) => r.t.code,
      hideBelow: 'sm',
    },
    {
      key: 'sent',
      header: 'Yuborilgan',
      cell: (r) => {
        const d = waitingDays(r.s.submittedAt);
        const waiting = r.s.status === 'submitted' || r.s.status === 'in_review';
        return (
          <span className="flex flex-col gap-0.5 whitespace-nowrap">
            <span className="inline-flex items-center gap-1.5 text-[14px]">
              {r.s.submittedAt ? fmtRelative(r.s.submittedAt, now) : '—'}
              {isFresh(r.s, now) && (
                <span className="inline-flex h-5 items-center gap-0.5 rounded-full bg-primary px-1.5 text-[11px] font-semibold text-primary-foreground">
                  <Sparkles className="size-2.5" /> Yangi
                </span>
              )}
              {waiting && r.s.submittedAt && (
                <span className={cn('inline-flex h-5 items-center gap-0.5 rounded-full px-1.5 text-[11px] font-medium', ageTone(d))} title="Navbatda kutish">
                  <Hourglass className="size-2.5" /> {d} kun
                </span>
              )}
            </span>
            <span className="inline-flex items-center gap-1.5 text-[12.5px] text-muted-foreground tabular">
              {fmtDateTime(r.s.submittedAt)}
              {r.s.lateDays ? (
                <span className="inline-flex items-center gap-0.5 rounded-full bg-[var(--tone-rose-bg)] px-1.5 text-[11px] font-medium text-[var(--tone-rose-fg)]" title={`${r.s.lateDays} kun kechikkan`}>
                  <Clock className="size-2.5" /> +{r.s.lateDays} kun
                </span>
              ) : null}
            </span>
          </span>
        );
      },
      sort: (r) => r.s.submittedAt,
      exportValue: (r) => fmtDateTime(r.s.submittedAt),
      hideBelow: 'sm',
    },
    { key: 'score', header: 'Ball', align: 'right', cell: (r) => <ScoreBadge score={subScore(src, r.s)} />, sort: (r) => subScore(src, r.s), exportValue: (r) => subScore(src, r.s) ?? '' },
    {
      key: 'find',
      header: 'Xato / ogohl.',
      cell: (r) => {
        const e = withEval(r);
        return (
          <span className="flex gap-1">
            {e.errors > 0 && <SeverityBadge severity="error" count={e.errors} />}
            {e.warnings > 0 && <SeverityBadge severity="warning" count={e.warnings} />}
            {!e.errors && !e.warnings && (
              <span className="inline-flex items-center gap-1 text-[12.5px] text-[var(--tone-green-fg)]">
                <CheckCircle2 className="size-3" /> toza
              </span>
            )}
          </span>
        );
      },
      sort: (r) => withEval(r).errors * 100 + withEval(r).warnings,
      exportValue: (r) => `${withEval(r).errors}/${withEval(r).warnings}`,
      hideBelow: 'sm',
    },
    {
      key: 'just',
      header: 'Izohlar',
      align: 'center',
      hideBelow: '2xl',
      cell: (r) => {
        const n = r.s.justifications.filter((j) => j.status === 'pending').length;
        return n ? (
          <span className="inline-flex h-[22px] items-center gap-1 rounded-full bg-[var(--tone-violet-bg)] px-2 text-[12px] font-medium text-[var(--tone-violet-fg)]" title="Qaror kutayotgan asoslash izohlari">
            <MessageSquareText className="size-3" /> {n}
          </span>
        ) : (
          <span className="text-xs text-muted-foreground">—</span>
        );
      },
      sort: (r) => r.s.justifications.filter((j) => j.status === 'pending').length,
      exportValue: (r) => r.s.justifications.filter((j) => j.status === 'pending').length,
    },
    { key: 'status', header: 'Holat', cell: (r) => <StatusBadge status={r.s.status} />, sort: (r) => r.s.status, exportValue: (r) => r.s.status, hideBelow: 'lg' },
    {
      key: 'cta',
      header: '',
      align: 'right',
      cell: (r) => {
        const pending = r.s.status === 'submitted' || r.s.status === 'in_review' || awaitsJustification(r);
        return (
          <span className="inline-flex items-center justify-end gap-1">
            <Button size="sm" variant="outline" className="hidden whitespace-nowrap xl:inline-flex">
              {pending ? "Ko'rib chiqish" : 'Ochish'} <ArrowRight />
            </Button>
            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <Button variant="ghost" size="icon-sm" aria-label="Amallar" className="text-muted-foreground" onClick={(e) => e.stopPropagation()}>
                  <MoreHorizontal />
                </Button>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="end" onClick={(e) => e.stopPropagation()}>
                <DropdownMenuItem onSelect={() => router.push(`/manager/review/${r.s.id}`)}>
                  <Eye /> {pending ? "Ko'rib chiqish" : 'Ochish'}
                </DropdownMenuItem>
                <DropdownMenuItem asChild>
                  <Link href={`/manager/campaigns/${r.c.id}`}>
                    <Activity /> Hisobot yuborish monitoringi
                  </Link>
                </DropdownMenuItem>
                <DropdownMenuItem asChild>
                  <Link href={`/manager/templates/${r.t.id}`}>
                    <PencilRuler /> {r.t.code} shakli
                  </Link>
                </DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>
          </span>
        );
      },
    },
  ];

  // eng yangi yuborilganlar (24 soat ichida) — navbat tepasida alohida ko'rsatiladi, eng yangisi birinchi
  const fresh = rows.filter((r) => isFresh(r.s, now)).sort((a, b) => (b.s.submittedAt ?? '').localeCompare(a.s.submittedAt ?? ''));

  const codes = Array.from(new Set(rows.map((r) => r.t.code))).sort((a, b) => a.localeCompare(b, 'uz', { numeric: true }));
  const hint: Record<Tab, string> = {
    queue: "AKM yuborgan va qaror kutayotgan hisobotlar. Eng eskisidan boshlang — kutish muddati 5 kundan oshsa qizil belgilanadi.",
    justify: 'Ogohlantirishlar bo\'yicha AKM yuborgan asoslash izohlari. Qabul qilingan izoh ball ayirmasini qaytaradi.',
    returned: "Tuzatish uchun AKMga qaytarilgan hisobotlar — qayta yuborilgach navbatga tushadi.",
    accepted: "Faol hisobot yuborishlarda qabul qilingan hisobotlar.",
  };

  const TAB_META: { v: Tab; label: string; dot: string }[] = [
    { v: 'queue', label: 'Navbatda', dot: 'bg-[var(--series-1)]' },
    { v: 'justify', label: 'Izoh kutmoqda', dot: 'bg-[#8b5cf6]' },
    { v: 'returned', label: 'Qaytarilgan', dot: 'bg-[var(--series-3)]' },
    { v: 'accepted', label: 'Qabul qilingan', dot: 'bg-[var(--series-4)]' },
  ];

  return (
    <div className="space-y-5">
      <PageHeader title="Ko'rib chiqish navbati" description="AKMlar yuborgan hisobotlar — eng eskisidan boshlang" className="mb-0" />
      <div className="-mx-1 overflow-x-auto px-1 pb-0.5">
        <FilterTabs
          value={tab}
          onValueChange={setTab}
          label="Holat bo'yicha"
          options={TAB_META.map((m) => ({
            value: m.v,
            label: (
              <>
                <span className={cn('size-1.5 rounded-full', m.dot)} />
                {m.label}
              </>
            ),
            count: counts[m.v],
            countClassName: (m.v === 'queue' || m.v === 'justify') && counts[m.v] > 0 ? 'bg-[var(--color-primary-soft)] text-[var(--color-primary-hex)]' : 'bg-[var(--chart-grid)]',
          }))}
        />
      </div>
      <p className="flex items-start gap-2 text-[13.5px] text-muted-foreground">
        <Info className="mt-0.5 size-4 shrink-0 text-[var(--color-text-faint)]" />
        {hint[tab]}
      </p>
      {tab === 'queue' && fresh.length > 0 && (
        <div className="fade-in-up rounded-2xl border border-[color-mix(in_oklab,var(--color-primary-hex),transparent_75%)] bg-[var(--color-primary-soft)] p-1">
          <div className="flex items-center gap-2 px-3 pt-2 pb-2 text-[13.5px] font-semibold text-[var(--color-primary-hex)]">
            <Sparkles className="size-4" /> Yangi kelgan hisobotlar
            <span className="inline-flex h-5 min-w-5 items-center justify-center rounded-full bg-primary px-1.5 text-[11px] text-primary-foreground tabular">{fresh.length}</span>
          </div>
          <ul className="divide-y overflow-hidden rounded-[12px] border bg-card">
            {fresh.slice(0, 3).map((r) => (
              <li key={r.s.id}>
                <Link href={`/manager/review/${r.s.id}`} className="flex items-center gap-3 px-3 py-2.5 transition-colors hover:bg-[var(--color-subtle)] focus-visible:bg-[var(--color-subtle)] focus-visible:outline-none">
                  <OrgAvatar name={r.o.name} />
                  <span className="min-w-0 flex-1">
                    <span className="block truncate text-[14px] font-medium">
                      {r.o.shortName} <span className="font-normal text-muted-foreground">· {r.t.code} {r.t.title}</span>
                    </span>
                    <span className="block text-[12.5px] text-muted-foreground">
                      {r.s.returnCount ? 'Tuzatilib qayta yuborildi' : 'Yuborildi'} {r.s.submittedAt ? fmtRelative(r.s.submittedAt, now) : ''}
                    </span>
                  </span>
                  <ScoreBadge score={subScore(src, r.s)} />
                  <span className="hidden items-center gap-1 text-[13px] font-semibold text-[var(--color-primary-hex)] sm:inline-flex">
                    Ko&apos;rib chiqish <ArrowRight className="size-4" />
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        </div>
      )}
      <DataTable
        key={order}
        rows={filtered}
        columns={columns}
        rowKey={(r) => r.s.id}
        loading={loading}
        searchText={(r) => `${r.o.name} ${r.region} ${r.t.code}`}
        searchPlaceholder="Tashkilot, hudud yoki shakl…"
        onRowClick={(r) => router.push(`/manager/review/${r.s.id}`)}
        initialSort={{ key: 'sent', dir: order }}
        rowClassName={(r) => (isFresh(r.s, now) ? 'bg-[color-mix(in_oklab,var(--color-primary-soft),transparent_40%)]' : undefined)}
        exportName={`kelgan_${tab}`}
        emptyTitle={tab === 'queue' ? "Navbat bo'sh — barcha hisobotlar ko'rib chiqilgan" : "Bu bo'limda hisobot yo'q"}
        toolbar={
          <>
            <Select value={code} onValueChange={setCode}>
              <SelectTrigger className="min-w-0 flex-1 sm:w-40 sm:flex-none" aria-label="Shakl">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="all">Barcha shakllar</SelectItem>
                {codes.map((c) => (
                  <SelectItem key={c} value={c}>
                    {c}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
            <Select value={order} onValueChange={(v) => setOrder(v as 'asc' | 'desc')}>
              <SelectTrigger className="min-w-0 flex-1 sm:w-44 sm:flex-none" aria-label="Tartib">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="asc">Eng eskisi birinchi</SelectItem>
                <SelectItem value="desc">Eng yangisi birinchi</SelectItem>
              </SelectContent>
            </Select>
            {tab === 'queue' && cleanIds.length > 0 && (
              <Button variant="outline" className="w-full sm:w-auto" onClick={() => setBulkOpen(true)} title="Bloklovchi/xato topilmasi va qaror kutayotgan izohi yo'q hisobotlar">
                <CheckCheck /> Toza hisobotlarni qabul qilish ({cleanIds.length})
              </Button>
            )}
          </>
        }
      />
      <ConfirmDialog
        open={bulkOpen}
        onOpenChange={setBulkOpen}
        title="Toza hisobotlarni qabul qilish"
        description={`${cleanIds.length} ta hisobot qabul qilinadi${code !== 'all' ? ` (${code} shakli)` : ''}. Ballar yuborilgan paytdagi holat bo'yicha qotiriladi, AKMlarga bildirishnoma yuboriladi.`}
        confirm={`${cleanIds.length} ta hisobotni qabul qilish`}
        confirmIcon={<CheckCheck />}
        onConfirm={async () => {
          const { accepted, skipped } = await reviewApi.bulkAccept(cleanIds);
          toast.success(`${accepted.length} ta hisobot qabul qilindi${skipped.length ? ` · ${skipped.length} tasi o'tkazib yuborildi (holati o'zgargan)` : ''}`);
        }}
      >
        <ul className="space-y-1.5 rounded-xl border bg-[var(--color-subtle)] px-4 py-3 text-[13px] text-muted-foreground">
          <li>• bloklovchi va xato topilmalari yo&apos;q</li>
          <li>• qaror kutayotgan asoslash izohi yo&apos;q</li>
          <li>• ogohlantirishlar ball ayirmasi bilan qoladi</li>
        </ul>
      </ConfirmDialog>
    </div>
  );
}
