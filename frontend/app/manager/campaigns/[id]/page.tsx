'use client';

// B4. E'lon monitoringi (Trendora): sarlavha va amallar, KPI kartalar, hududlar bo'yicha progress,
// filtrlar va tashkilotlar matritsasi (qatorlar — hudud bo'yicha guruhlangan tashkilotlar, ustunlar — shakllar).

import { Fragment, useMemo, useState } from 'react';
import Link from 'next/link';
import { useParams, useRouter } from 'next/navigation';
import { ArrowLeft, Bell, BellRing, CalendarClock, CalendarPlus, CheckCircle2, CheckSquare, ChevronDown, ChevronRight, Clock, Copy, Download, Lock, MapPinned, Megaphone, Pencil, RotateCcw, Send, Sparkles, Trash2, X } from 'lucide-react';
import { toast } from 'sonner';
import type { SubmissionStatus } from '@/types';
import { cn } from '@/lib/utils';
import { Button } from '@/components/ui/button';
import { Checkbox } from '@/components/ui/checkbox';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { PageHeader, Section } from '@/components/common/PageHeader';
import { Bar } from '@/components/common/visual';
import { CampaignStatus } from '@/components/common/CampaignStatus';
import { EmptyState, ErrorState, ProgressLine } from '@/components/common/states';
import { ScoreBadge, STATUS_DOT, StatusBadge } from '@/components/common/badges';
import { KpiCard } from '@/components/common/KpiCard';
import { ConfirmDialog } from '@/components/report/dialogs';
import { useCampaign, useCampaignResults, useNow, useOrgs, useRegions, useSource } from '@/services/hooks';
import { campaignsApi, closePreview, effectiveDeadline, publishPlan } from '@/services/api';
import { campaignSubs, campaignSummary, orgStatus, regionProgress } from '@/services/campaignStats';
import { subScore } from '@/services/evaluation';
import { deadlineInfo, fmtDateTime, fmtNum } from '@/lib/format';
import { periodTitle } from '@/lib/periods';
import { exportRowsToExcel } from '@/lib/excel/simple';
import { useT } from '@/lib/i18n/react';

const ALL_STATUSES = ['not_started', 'draft', 'submitted', 'in_review', 'returned', 'accepted', 'missed'] as const;
/** Hali yuborilmagan (ishi qolgan) holatlar — eslatma faqat shularga */
const REMAINING: SubmissionStatus[] = ['not_started', 'draft', 'returned'];

/**
 * "Demo javoblar" (70% ni ko'rib chiqishsiz qabul qiladi) — faqat demo rejimida: NEXT_PUBLIC_DEMO=1,
 * yoki o'rnatilmagan bo'lsa — development'da ko'rinadi, production build'da yashirin.
 */
// «Demo javoblar» (javob imitatsiyasi) — faqat backendsiz lokal demo rejimida; haqiqiy serverda yo'q
const DEMO_TOOLS =
  process.env.NEXT_PUBLIC_AKM_DRF !== '1' && (process.env.NEXT_PUBLIC_DEMO ? process.env.NEXT_PUBLIC_DEMO === '1' : process.env.NODE_ENV !== 'production');

/** Matritsa katagi rangi — holat bo'yicha (Tailwind uchun statik) */
const CELL: Record<SubmissionStatus, string> = {
  not_started: 'border-dashed border-input bg-transparent text-muted-foreground',
  draft: 'border-transparent bg-[var(--tone-sky-bg)] text-[var(--tone-sky-fg)]',
  submitted: 'border-transparent bg-[var(--tone-blue-bg)] text-[var(--tone-blue-fg)]',
  in_review: 'border-transparent bg-[var(--tone-violet-bg)] text-[var(--tone-violet-fg)]',
  returned: 'border-transparent bg-[var(--tone-amber-bg)] text-[var(--tone-amber-fg)]',
  accepted: 'border-transparent bg-[var(--tone-green-bg)] text-[var(--tone-green-fg)]',
  missed: 'border-transparent bg-[var(--tone-rose-bg)] text-[var(--tone-rose-fg)]',
};

export default function CampaignMonitorPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const t = useT();
  const campaign = useCampaign(id);
  const src = useSource();
  const orgs = useOrgs();
  const regions = useRegions();
  const now = useNow(60_000);
  const { results, ready, progress } = useCampaignResults(campaign?.status === 'draft' ? null : campaign?.id);
  const subs = useMemo(() => campaignSubs(src, campaign), [src, campaign]);
  const summary = useMemo(() => campaignSummary(results, subs), [results, subs]);
  const regionsP = useMemo(() => regionProgress(regions, orgs, subs).filter((r) => r.total > 0), [regions, orgs, subs]);

  const [region, setRegion] = useState('all');
  const [status, setStatus] = useState<'all' | SubmissionStatus>('all');
  const [minScore, setMinScore] = useState('');
  const [maxScore, setMaxScore] = useState('');
  const [collapsed, setCollapsed] = useState<Set<string>>(new Set());
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [extend, setExtend] = useState<null | { orgId: string | null }>(null);
  const [confirm, setConfirm] = useState<null | 'publish' | 'delete' | 'close' | 'demo'>(null);
  const [includeExtended, setIncludeExtended] = useState(false);
  // filtr o'zgarsa tanlov tozalanadi — yashirin tashkilotlarga bilmasdan eslatma ketmasin
  const filterSetter =
    <T,>(set: (v: T) => void) =>
    (v: T) => {
      set(v);
      setSelected(new Set());
    };
  const changeRegion = filterSetter(setRegion);
  const changeStatus = filterSetter(setStatus);
  const changeMin = filterSetter(setMinScore);
  const changeMax = filterSetter(setMaxScore);

  // ishi qolgan tashkilotlar (eslatma faqat ularga)
  const remaining = useMemo(() => new Set(subs.filter((s) => REMAINING.includes(s.status)).map((s) => s.orgId)), [subs]);

  const codes = useMemo(() => (campaign ? campaign.templateIds.map((x) => src.template(x.templateId)).filter(Boolean).map((t) => t!.code) : []), [campaign, src]);
  const subIndex = useMemo(() => {
    const m = new Map<string, (typeof subs)[number]>();
    for (const s of subs) m.set(`${s.orgId}|${src.template(s.templateId)?.code}`, s);
    return m;
  }, [subs, src]);

  const groups = useMemo(() => {
    const inCampaign = new Set(subs.map((s) => s.orgId));
    return regions
      .filter((r) => region === 'all' || r.id === region)
      .map((r) => {
        const list = orgs
          .filter((o) => o.regionId === r.id && inCampaign.has(o.id))
          .sort((a, b) => (a.level === b.level ? a.shortName.localeCompare(b.shortName, 'uz') : a.level === 'region' ? -1 : 1))
          .filter((o) => {
            const res = results.get(o.id);
            if (status !== 'all' && !codes.some((c) => subIndex.get(`${o.id}|${c}`)?.status === status)) return false;
            const sc = res?.score?.total;
            if (minScore && (sc === undefined || sc < Number(minScore))) return false;
            if (maxScore && (sc === undefined || sc > Number(maxScore))) return false;
            return true;
          });
        return { region: r, orgs: list };
      })
      .filter((g) => g.orgs.length);
  }, [regions, orgs, subs, region, status, minScore, maxScore, results, codes, subIndex]);

  if (!campaign) return <ErrorState title="Hisobot yuborish topilmadi" description="Havola noto'g'ri yoki hisobot yuborish o'chirilgan." />;

  const exportMatrix = () => {
    const rows: (string | number)[][] = [];
    for (const g of groups)
      for (const o of g.orgs)
        rows.push([g.region.shortName, o.name, ...codes.map((c) => {
          const s = subIndex.get(`${o.id}|${c}`);
          return s ? `${t(`status.${s.status}`)}${subScore(src, s) !== null ? ` (${subScore(src, s)})` : ''}` : '';
        }), results.get(o.id)?.score?.total ?? '']);
    exportRowsToExcel(`monitoring_${campaign.period}`, ['Hudud', 'Tashkilot', ...codes, 'Ball'], rows);
  };

  const dl = deadlineInfo(campaign.deadline, now);
  const canRemind = campaign.status === 'published';
  const scheduled = campaign.status === 'published' && new Date(campaign.opensAt) > now;
  const shownLagging = groups.flatMap((g) => g.orgs).filter((o) => remaining.has(o.id));
  const plan = confirm === 'publish' ? publishPlan(campaign) : null;
  const cp = confirm === 'close' ? closePreview(campaign, now) : null;
  const sentPct = summary.subsTotal ? summary.subsSent / summary.subsTotal : 0;
  const filtersActive = region !== 'all' || status !== 'all' || Boolean(minScore) || Boolean(maxScore);
  const shownOrgs = groups.reduce((a, g) => a + g.orgs.length, 0);
  const clearFilters = () => {
    setRegion('all');
    setStatus('all');
    setMinScore('');
    setMaxScore('');
    setSelected(new Set());
  };

  return (
    <div className="space-y-6">
      <PageHeader
        className="mb-0"
        eyebrow={
          <Link href="/manager/campaigns" className="inline-flex items-center gap-1 transition hover:text-[var(--color-primary-hex)]">
            <ArrowLeft className="size-3.5" /> Hisobot yuborish · monitoring
          </Link>
        }
        title={campaign.title}
        description={
          <span className="flex flex-wrap items-center gap-x-2 gap-y-1">
            <CampaignStatus status={campaign.status} />
            {scheduled && (
              <span className="inline-flex h-[22px] items-center gap-1.5 rounded-full bg-[var(--tone-blue-bg)] px-2 text-[12px] font-medium text-[var(--tone-blue-fg)]" title="Ochilish sanasigacha AKMlar yubora olmaydi">
                <CalendarClock className="size-3" /> Rejalashtirilgan · {fmtDateTime(campaign.opensAt)} da ochiladi
              </span>
            )}
            <span>
              {periodTitle(campaign.period)} · muddat <span className="font-medium text-foreground tabular">{fmtDateTime(campaign.deadline)}</span>
              {campaign.status === 'published' && (
                <span className={cn(dl.tone === 'overdue' && 'text-[var(--tone-rose-fg)]', dl.tone === 'soon' && 'text-[var(--tone-amber-fg)]')}> · {dl.overdue ? "muddat o'tgan" : dl.label}</span>
              )}
            </span>
            {campaign.extensions.length > 0 && <span className="text-[13px]">· {campaign.extensions.length} ta uzaytirish</span>}
          </span>
        }
        actions={
          // o'z konteyneri: keng ekranda bir qatorda (sarlavha tavsifi o'raladi), torroqda o'ngga tekislanib o'raladi
          <div className="flex flex-wrap items-center gap-2.5 md:justify-end xl:flex-nowrap">
            {campaign.status === 'draft' && (
              <>
                <Button variant="outline" className="text-destructive" onClick={() => setConfirm('delete')}>
                  <Trash2 /> O&apos;chirish
                </Button>
                <Button variant="outline" asChild>
                  <Link href={`/manager/campaigns/new?edit=${campaign.id}`}>
                    <Pencil /> Tahrirlash
                  </Link>
                </Button>
                <Button onClick={() => setConfirm('publish')}>
                  <Megaphone /> Yuborish
                </Button>
              </>
            )}
            {campaign.status !== 'draft' && (
              <Button variant="outline" asChild title="Shu sozlamalar bilan keyingi davr uchun yangi hisobot yuborish">
                <Link href={`/manager/campaigns/new?from=${campaign.id}`}>
                  <Copy /> Nusxa olish
                </Link>
              </Button>
            )}
            {campaign.status === 'published' && (
              <>
                {DEMO_TOOLS && (
                  <Button variant="outline" title="Demo: boshqa AKMlar uchun javob imitatsiyasi (konstruktorda yaratilgan shakl zanjirini ko'rsatish uchun)" onClick={() => setConfirm('demo')}>
                    <Sparkles /> Demo javoblar
                  </Button>
                )}
                <Button
                  variant="outline"
                  onClick={() => {
                    setIncludeExtended(false);
                    setConfirm('close');
                  }}
                >
                  <Lock /> Yopish
                </Button>
                <Button onClick={() => setExtend({ orgId: null })}>
                  <CalendarPlus /> Muddatni uzaytirish
                </Button>
              </>
            )}
          </div>
        }
      />

      {campaign.status === 'draft' ? (
        <EmptyState icon={<Megaphone />} title="Hisobot yuborish hali qoralama" description="Yuborilgandan so'ng tashkilotlar uchun hisobotlar yaratiladi va monitoring shu yerda ko'rinadi." />
      ) : (
        <>
          <div className="grid grid-cols-2 gap-3 sm:gap-4 xl:grid-cols-4">
            <KpiCard label="To'liq yuborgan" value={`${summary.fullySent}/${summary.orgs}`} sub={`${summary.subsSent}/${summary.subsTotal} shakl · ${fmtNum(sentPct * 100, 0)}%`} icon={<Send />} accent="green" progress={summary.orgs ? summary.fullySent / summary.orgs : 0} />
            <KpiCard label="Ko'rib chiqilmoqda" value={summary.awaitingReview} sub="navbatda kutmoqda" icon={<Clock />} href="/manager/inbox" />
            <KpiCard label="Qaytarilgan" value={summary.returned} sub={`tuzatishda · muddati o'tgan: ${summary.missed}`} icon={<RotateCcw />} href="/manager/inbox?tab=returned" />
            <KpiCard label="O'rtacha ball" value={summary.avgScore !== null ? fmtNum(summary.avgScore, 1) : '—'} sub={summary.onTimePct !== null ? `o'z vaqtida: ${fmtNum(summary.onTimePct, 0)}%` : "tashkilotlar bo'yicha"} icon={<CheckCircle2 />} />
          </div>
          {!ready && <ProgressLine value={progress} />}

          {/* hududlar bo'yicha progress */}
          <Section
            title="Hududlar bo'yicha progress"
            description="Yuborilgan shakllar ulushi — hududni bosib jadvalni filtrlang"
            actions={
              region !== 'all' ? (
                <Button variant="outline" size="sm" onClick={() => changeRegion('all')}>
                  <X /> Barcha hududlar
                </Button>
              ) : undefined
            }
          >
            <ul className="grid gap-x-8 gap-y-1 md:grid-cols-2 xl:grid-cols-3">
              {regionsP.map((r) => {
                const on = region === r.region.id;
                return (
                  <li key={r.region.id}>
                    <button
                      type="button"
                      onClick={() => changeRegion(on ? 'all' : r.region.id)}
                      aria-pressed={on}
                      title={`${r.sent}/${r.total} yuborilgan, ${r.accepted} qabul qilingan`}
                      className={cn('-mx-2 block w-[calc(100%+16px)] rounded-[10px] px-2 py-2 text-left transition hover:bg-secondary/70', on && 'bg-[var(--color-primary-soft)] hover:bg-[var(--color-primary-soft)]')}
                    >
                      <span className="mb-2 flex items-baseline justify-between gap-2 text-[14px]">
                        <span className={cn('truncate', on && 'font-semibold text-[var(--color-primary-hex)]')}>{r.region.shortName}</span>
                        <span className="shrink-0 text-[13px] text-muted-foreground tabular">
                          <span className="text-[var(--color-text-faint)]">
                            {r.sent}/{r.total}
                          </span>{' '}
                          · {fmtNum(r.pct * 100, 0)}%
                        </span>
                      </span>
                      <Bar value={r.pct} tone="auto" />
                    </button>
                  </li>
                );
              })}
            </ul>
          </Section>

          {/* tashkilotlar matritsasi */}
          <Section
            title="Tashkilotlar"
            description={`${shownOrgs} ta tashkilot ko'rsatilmoqda`}
            icon={<MapPinned />}
            bodyClassName="p-0"
            actions={
              <Button variant="outline" size="sm" onClick={exportMatrix}>
                <Download /> Excel
              </Button>
            }
          >
            {/* filtrlar */}
            <div className="flex flex-wrap items-end gap-3 border-b bg-[var(--color-subtle)] px-5 py-4">
              <div className="w-full min-w-0 space-y-1.5 sm:w-auto">
                <Label className="text-[12.5px] font-medium text-muted-foreground">Hudud</Label>
                <Select value={region} onValueChange={changeRegion}>
                  <SelectTrigger className="w-full sm:w-44">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="all">Barcha hududlar</SelectItem>
                    {regions.map((r) => (
                      <SelectItem key={r.id} value={r.id}>
                        {r.shortName}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
              <div className="w-full min-w-0 space-y-1.5 sm:w-auto">
                <Label className="text-[12.5px] font-medium text-muted-foreground">Holat (kamida bitta shakl)</Label>
                <Select value={status} onValueChange={(v) => changeStatus(v as typeof status)}>
                  <SelectTrigger className="w-full sm:w-48">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="all">Barchasi</SelectItem>
                    {ALL_STATUSES.map((s) => (
                      <SelectItem key={s} value={s}>
                        <span className={cn('size-2 rounded-full', STATUS_DOT[s])} />
                        {t(`status.${s}`)}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
              <div className="space-y-1.5">
                <Label className="text-[12.5px] font-medium text-muted-foreground">Ball oralig&apos;i</Label>
                <div className="flex items-center gap-1.5">
                  <Input className="w-20" placeholder="min" inputMode="numeric" value={minScore} onChange={(e) => changeMin(e.target.value)} aria-label="Minimal ball" />
                  <span className="text-muted-foreground">–</span>
                  <Input className="w-20" placeholder="max" inputMode="numeric" value={maxScore} onChange={(e) => changeMax(e.target.value)} aria-label="Maksimal ball" />
                </div>
              </div>
              {filtersActive && (
                <Button variant="ghost" onClick={clearFilters} className="text-muted-foreground">
                  <X /> Tozalash
                </Button>
              )}
              {canRemind && shownLagging.length > 0 && (
                <Button variant="outline" className="w-full sm:ml-auto sm:w-auto" onClick={() => setSelected(new Set(shownLagging.map((o) => o.id)))} title="Ko'rsatilayotganlar orasida hali to'liq yubormagan tashkilotlar">
                  <BellRing /> Barcha qolib ketganlarni tanlash ({shownLagging.length})
                </Button>
              )}
            </div>

            {canRemind && selected.size > 0 && (
              <div className="fade-in-up sticky top-2 z-10 mx-4 mt-4 flex flex-wrap items-center gap-3 rounded-xl border border-[var(--color-primary-ghost)] bg-[var(--color-primary-soft)] px-4 py-2.5 text-[14px] text-[var(--color-primary-hex)] shadow-[var(--shadow-card)]">
                <CheckSquare className="size-4" />
                <span>
                  <b className="font-semibold tabular">{selected.size}</b> ta tashkilot tanlandi
                </span>
                <div className="ml-auto flex items-center gap-2">
                  <Button variant="outline" size="sm" onClick={() => setSelected(new Set())}>
                    Bekor qilish
                  </Button>
                  <Button
                    size="sm"
                    onClick={async () => {
                      try {
                        const n = await campaignsApi.remind(campaign.id, [...selected]);
                        toast.success(`${n} ta tashkilotga eslatma yuborildi`);
                        setSelected(new Set());
                      } catch (e) {
                        toast.error((e as Error).message);
                      }
                    }}
                  >
                    <Bell /> Eslatma yuborish ({selected.size})
                  </Button>
                </div>
              </div>
            )}

            {groups.length === 0 ? (
              <EmptyState
                title="Filtrga mos tashkilot yo'q"
                description="Filtrlarni o'zgartiring yoki tozalang."
                className="m-5"
                action={
                  <Button variant="outline" onClick={clearFilters}>
                    <X /> Filtrlarni tozalash
                  </Button>
                }
              />
            ) : (
              <div className="overflow-x-auto px-4 pt-4 pb-2">
                <table className="w-full border-separate border-spacing-0 text-[13px]">
                  <thead>
                    <tr className="text-muted-foreground [&>th]:h-10 [&>th]:border-y [&>th]:bg-secondary [&>th:first-child]:rounded-l-[10px] [&>th:first-child]:border-l [&>th:last-child]:rounded-r-[10px] [&>th:last-child]:border-r">
                      <th className="w-10 pl-3.5" />
                      <th className="px-2 text-left font-medium whitespace-nowrap">Tashkilot</th>
                      <th className="hidden px-2 text-left font-medium lg:table-cell">Holat</th>
                      {codes.map((c) => (
                        <th key={c} className="px-1 text-center font-mono text-[12px] font-semibold text-foreground">
                          {c}
                        </th>
                      ))}
                      <th className="px-2 text-right font-medium">Ball</th>
                      <th className="w-10 pr-2" />
                    </tr>
                  </thead>
                  <tbody>
                    {groups.map((g) => {
                      const closed = collapsed.has(g.region.id);
                      const sent = g.orgs.filter((o) => orgStatus(results.get(o.id)) === 'accepted' || orgStatus(results.get(o.id)) === 'in_review').length;
                      const gp = g.orgs.length ? sent / g.orgs.length : 0;
                      const lagging = g.orgs.filter((o) => remaining.has(o.id));
                      return (
                        <Fragment key={g.region.id}>
                          <tr className="[&>td]:border-b">
                            <td className="pt-3 pb-2 pl-3.5">
                              {canRemind && (
                                <Checkbox
                                  checked={lagging.length > 0 && lagging.every((o) => selected.has(o.id))}
                                  disabled={lagging.length === 0}
                                  onCheckedChange={(v) => {
                                    const n = new Set(selected);
                                    lagging.forEach((o) => (v ? n.add(o.id) : n.delete(o.id)));
                                    setSelected(n);
                                  }}
                                  aria-label={`${g.region.shortName}: qolib ketganlarni tanlash`}
                                  title={lagging.length ? `${lagging.length} ta qolib ketgan tashkilot` : "Hududda hamma yuborgan"}
                                />
                              )}
                            </td>
                            <td colSpan={codes.length + 4} className="px-2 pt-3 pb-2">
                              <button
                                className="flex w-full items-center gap-2.5 text-left"
                                onClick={() => setCollapsed((c) => { const n = new Set(c); if (n.has(g.region.id)) n.delete(g.region.id); else n.add(g.region.id); return n; })}
                                aria-expanded={!closed}
                              >
                                {closed ? <ChevronRight className="size-4 text-muted-foreground" /> : <ChevronDown className="size-4 text-muted-foreground" />}
                                <span className="text-[14px] font-semibold">{g.region.name}</span>
                                <span className="hidden w-28 sm:block">
                                  <Bar value={gp} tone="auto" className="h-1.5" />
                                </span>
                                <span className="text-[12.5px] text-muted-foreground tabular">
                                  {sent}/{g.orgs.length} yuborgan
                                </span>
                              </button>
                            </td>
                          </tr>
                          {!closed &&
                            g.orgs.map((o) => {
                              const r = results.get(o.id);
                              const isSel = selected.has(o.id);
                              return (
                                <tr key={o.id} className={cn('transition-colors [&>td]:border-b hover:[&>td]:bg-secondary/60', isSel && '[&>td]:bg-[var(--color-primary-soft)] hover:[&>td]:bg-[var(--color-primary-soft)]')}>
                                  <td className="py-2 pl-3.5">
                                    {canRemind && (
                                      <Checkbox
                                        checked={isSel}
                                        disabled={!remaining.has(o.id) && !isSel}
                                        title={remaining.has(o.id) ? undefined : 'Barcha shakllar yuborilgan — eslatma kerak emas'}
                                        onCheckedChange={(v) => { const n = new Set(selected); if (v) n.add(o.id); else n.delete(o.id); setSelected(n); }}
                                        aria-label={`${o.shortName}: eslatma uchun tanlash`}
                                      />
                                    )}
                                  </td>
                                  <td className="max-w-[260px] px-2 py-2">
                                    <span className="flex min-w-0 items-center gap-1.5">
                                      <span className={cn('truncate text-[13.5px]', o.level === 'region' && 'font-semibold')}>{o.shortName}</span>
                                      {o.level === 'region' && <span className="shrink-0 rounded-full bg-[var(--tone-blue-bg)] px-1.5 text-[10.5px] font-medium text-[var(--tone-blue-fg)]">viloyat</span>}
                                    </span>
                                  </td>
                                  <td className="hidden px-2 py-2 lg:table-cell">
                                    <StatusBadge status={orgStatus(r)} />
                                  </td>
                                  {codes.map((c) => {
                                    const s = subIndex.get(`${o.id}|${c}`);
                                    if (!s) return <td key={c} />;
                                    const sc = ['submitted', 'in_review', 'accepted', 'missed'].includes(s.status) ? subScore(src, s) : null;
                                    return (
                                      <td key={c} className="px-0.5 py-1.5 text-center">
                                        <button
                                          onClick={() => router.push(`/manager/review/${s.id}`)}
                                          className={cn('inline-flex h-7 w-[52px] items-center justify-center gap-1 rounded-[8px] border text-[11.5px] font-semibold tabular transition hover:ring-2 hover:ring-[var(--color-primary-ghost)]', CELL[s.status])}
                                          title={`${c}: ${t(`status.${s.status}`)}${sc !== null ? ` · ${sc} ball` : ''}`}
                                          aria-label={`${o.shortName}, ${c}: ${t(`status.${s.status}`)}`}
                                        >
                                          <span className={cn('size-1.5 shrink-0 rounded-full', STATUS_DOT[s.status])} />
                                          {sc !== null ? Math.round(sc) : ''}
                                        </button>
                                      </td>
                                    );
                                  })}
                                  <td className="px-2 text-right">
                                    <ScoreBadge score={r?.score?.total ?? null} />
                                  </td>
                                  <td className="pr-2">
                                    {campaign.status === 'published' && (
                                      <Button variant="ghost" size="icon-sm" className="text-muted-foreground" title="Muddatni shu tashkilot uchun uzaytirish" aria-label="Muddatni uzaytirish" onClick={() => setExtend({ orgId: o.id })}>
                                        <CalendarPlus />
                                      </Button>
                                    )}
                                  </td>
                                </tr>
                              );
                            })}
                        </Fragment>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
            <div className="flex flex-wrap items-center gap-2 border-t px-5 py-3.5">
              <span className="mr-1 text-[13px] font-medium text-muted-foreground">Belgilar:</span>
              {ALL_STATUSES.map((s) => (
                <StatusBadge key={s} status={s} />
              ))}
              <span className="text-[12.5px] text-muted-foreground">· katakdagi raqam — shakl bali, bosing — ko&apos;rib chiqish</span>
            </div>
          </Section>
        </>
      )}

      <ConfirmDialog
        open={confirm === 'publish'}
        onOpenChange={(o) => !o && setConfirm(null)}
        title="Yuborishni tasdiqlang"
        description={plan ? `${plan.orgs} ta AKM, ${plan.reports.length} ta hisobot yaratiladi. AKMlarga bildirishnoma yuboriladi.` : undefined}
        confirm="Yuborish"
        confirmIcon={<Megaphone />}
        onConfirm={async () => {
          await campaignsApi.publish(campaign.id);
          toast.success("Yuborildi");
        }}
      >
        <p className="rounded-xl border bg-[var(--color-subtle)] px-4 py-3 text-[13px] text-muted-foreground">
          Yuborilgan zahoti AKMlar to&apos;ldirib yuborishni boshlashi mumkin.
        </p>
      </ConfirmDialog>
      <ConfirmDialog
        open={confirm === 'delete'}
        onOpenChange={(o) => !o && setConfirm(null)}
        title="Qoralamani o'chirish"
        description={`«${campaign.title}» qoralamasi butunlay o'chiriladi. Bu amalni bekor qilib bo'lmaydi.`}
        confirm="O'chirish"
        confirmIcon={<Trash2 />}
        destructive
        onConfirm={async () => {
          await campaignsApi.remove(campaign.id);
          toast.success("Qoralama o'chirildi");
          router.push('/manager/campaigns');
        }}
      />
      <ConfirmDialog
        open={confirm === 'demo'}
        onOpenChange={(o) => !o && setConfirm(null)}
        title="Demo javoblar"
        description="Demo rejimi: boshlanmagan hisobotlarning 70% i ko'rib chiqishsiz «qabul qilingan» holatiga o'tkaziladi."
        confirm="Davom etish"
        confirmIcon={<Sparkles />}
        onConfirm={async () => {
          await campaignsApi.simulateResponses(campaign.id);
          toast.success("Demo: boshlanmagan hisobotlarning 70% i qabul qilingan holatga o'tkazildi");
        }}
      />
      <ConfirmDialog
        open={confirm === 'close'}
        onOpenChange={(o) => !o && setConfirm(null)}
        title="Hisobot yuborishni yopish"
        description="Yopilgandan keyin AKMlar hisobot yubora olmaydi va qaytarib bo'lmaydi. Bu amalni bekor qilib bo'lmaydi."
        confirm="Hisobot yuborishni yopish"
        confirmIcon={<Lock />}
        destructive
        confirmDisabled={Boolean(cp?.extendedOrgs.length) && !includeExtended}
        onConfirm={async () => {
          await campaignsApi.close(campaign.id, { includeExtended });
          toast.success("Hisobot yuborish yopildi");
        }}
      >
        {cp && (
          <div className="space-y-3 text-[13px]">
            <ul className="divide-y overflow-hidden rounded-xl border">
              <CloseRow label="Yuborilmagan shakllar → muddati o'tgan (0 ball)" value={cp.unsent} tone={cp.unsent ? 'rose' : undefined} />
              <CloseRow label="Qaytarilgan (tuzatilmoqda) → muddati o'tgan (0 ball)" value={cp.returned} tone={cp.returned ? 'rose' : undefined} />
              <CloseRow label="Ko'rib chiqish kutmoqda — yopilgach faqat qabul qilish mumkin" value={cp.awaitingReview} />
              <CloseRow label="Uzaytirilgan muddati hali tugamagan tashkilotlar" value={cp.extendedOrgs.length} tone={cp.extendedOrgs.length ? 'amber' : undefined} />
            </ul>
            {cp.deadlinePending && (
              <p className="text-[var(--tone-amber-fg)]">Diqqat: umumiy muddat ({fmtDateTime(campaign.deadline)}) hali tugamagan.</p>
            )}
            {cp.extendedOrgs.length > 0 && (
              <label className="flex cursor-pointer items-start gap-2.5 rounded-xl border border-[color-mix(in_oklab,var(--tone-amber-fg),transparent_75%)] bg-[var(--tone-amber-bg)] px-3.5 py-3 text-[var(--tone-amber-fg)]">
                <Checkbox className="mt-0.5" checked={includeExtended} onCheckedChange={(v) => setIncludeExtended(v === true)} />
                <span>
                  Muddati uzaytirilgan {cp.extendedOrgs.length} ta tashkilot (
                  {cp.extendedOrgs
                    .slice(0, 4)
                    .map((id) => orgs.find((o) => o.id === id)?.shortName ?? id)
                    .join(', ')}
                  {cp.extendedOrgs.length > 4 ? '…' : ''}) ham yopilsin — ularning yuborilmagan hisobotlari muddati o&apos;tgan bo&apos;ladi
                </span>
              </label>
            )}
          </div>
        )}
      </ConfirmDialog>

      <ExtendDialog
        key={extend ? extend.orgId ?? 'all' : 'closed'}
        campaignId={campaign.id}
        target={extend}
        onClose={() => setExtend(null)}
        orgName={extend?.orgId ? orgs.find((o) => o.id === extend.orgId)?.shortName : undefined}
        current={extend?.orgId ? effectiveDeadline(campaign, extend.orgId) : campaign.deadline}
      />
    </div>
  );
}

function CloseRow({ label, value, tone }: { label: string; value: number; tone?: 'rose' | 'amber' }) {
  return (
    <li className="flex items-center justify-between gap-3 px-3.5 py-2.5">
      <span className="text-muted-foreground">{label}</span>
      <b className={cn('font-semibold tabular', tone === 'rose' && 'text-[var(--tone-rose-fg)]', tone === 'amber' && 'text-[var(--tone-amber-fg)]')}>{value}</b>
    </li>
  );
}

/** Toshkent vaqtidagi "YYYY-MM-DDTHH:mm" ga kun qo'shish (O'zbekistonda yozgi vaqt yo'q — +05:00 doimiy) */
function plusDaysLocal(local: string, days: number): string {
  const t = new Date(`${local}:00+05:00`).getTime() + days * 86_400_000;
  return new Date(t + 5 * 3_600_000).toISOString().slice(0, 16);
}

function ExtendDialog({ campaignId, target, onClose, orgName, current }: { campaignId: string; target: { orgId: string | null } | null; onClose: () => void; orgName?: string; current: string }) {
  // standart — amaldagi muddatdan 3 kun keyin (tez tanlash tugmalari bilan)
  const [date, setDate] = useState(() => plusDaysLocal(current.slice(0, 16), 3));
  const later = `${date}:00+05:00` > current;
  const [reason, setReason] = useState('');
  const [busy, setBusy] = useState(false);
  return (
    <Dialog open={Boolean(target)} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>Muddatni uzaytirish</DialogTitle>
          <DialogDescription>{orgName ? `Faqat ${orgName} uchun` : 'Barcha tashkilotlar uchun'}. Muddati o&apos;tgan hisobotlar qayta ochiladi.</DialogDescription>
        </DialogHeader>
        <div className="space-y-4">
          <div className="space-y-1.5">
            <Label>Yangi muddat</Label>
            <Input type="datetime-local" value={date} onChange={(e) => setDate(e.target.value)} />
            <div className="flex flex-wrap gap-1.5" role="group" aria-label="Tez tanlash">
              {[1, 3, 7].map((d) => {
                const v = plusDaysLocal(current.slice(0, 16), d);
                return (
                  <button
                    key={d}
                    type="button"
                    onClick={() => setDate(v)}
                    aria-pressed={date === v}
                    className={cn(
                      'inline-flex h-7 items-center rounded-full border px-2.5 text-[12.5px] font-medium transition-colors',
                      date === v ? 'border-[var(--color-primary-hex)] bg-[var(--color-primary-soft)] text-[var(--color-primary-hex)]' : 'bg-card text-muted-foreground hover:bg-secondary',
                    )}
                  >
                    +{d} kun
                  </button>
                );
              })}
            </div>
            <div className={cn('text-[12.5px]', later ? 'text-muted-foreground' : 'text-[var(--tone-amber-fg)]')}>
              Amaldagi muddat: {fmtDateTime(current)}
              {!later && " — yangi muddat undan keyin bo'lishi kerak"}
            </div>
          </div>
          <div className="space-y-1.5">
            <Label>Sabab (majburiy)</Label>
            <Input value={reason} onChange={(e) => setReason(e.target.value)} placeholder="Masalan: internet uzilishi, hudud murojaati" />
          </div>
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>
            Bekor qilish
          </Button>
          <Button
            disabled={busy || reason.trim().length < 3 || !later}
            onClick={async () => {
              setBusy(true);
              try {
                await campaignsApi.extend(campaignId, target!.orgId, `${date}:00+05:00`, reason.trim());
                toast.success(`Muddat ${fmtDateTime(`${date}:00+05:00`)} gacha uzaytirildi`, { description: orgName ? `${orgName}ga bildirishnoma yuborildi` : 'AKMlarga bildirishnoma yuborildi' });
                onClose();
              } catch (e) {
                toast.error((e as Error).message);
              } finally {
                setBusy(false);
              }
            }}
          >
            Uzaytirish
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
