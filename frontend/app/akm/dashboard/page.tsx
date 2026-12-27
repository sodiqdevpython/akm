'use client';

// A1. AKM bosh sahifasi (Trendora "Dashboard"):
// amallar qatori → 4 ta KPI → shakllar jarayoni → muddatlar taqvimi + e'tibor talab qiladi.
// Ball va reyting AKMga ko'rsatilmaydi — ular faqat rahbar va boshqaruvchida.

import { useState, type ReactNode } from 'react';
import Link from 'next/link';
import {
  BarChart3,
  Building2,
  CalendarClock,
  CalendarDays,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  ClipboardList,
  FilePlus2,
  PenLine,
  RotateCcw,
  Send,
} from 'lucide-react';
import { cn } from '@/lib/utils';
import { Button } from '@/components/ui/button';
import { Section, PageTitle } from '@/components/common/PageHeader';
import { KpiCard } from '@/components/common/KpiCard';
import { EmptyState, PageSkeleton } from '@/components/common/states';
import { TONE, type Tone } from '@/components/common/badges';
import { Legend } from '@/components/charts/chart-kit';
import { useCurrentOrg, useNow, useOrgActiveCampaign, useOrgSubmissions, useSource } from '@/services/hooks';
import { useDb } from '@/services/store';
import { effectiveDeadline, isMyNotification } from '@/services/api';
import { fillRatio } from '@/services/evaluation';
import { deadlineInfo } from '@/lib/format';
import { periodTitle } from '@/lib/periods';
import { profileCompleteness } from '@/lib/profile';
import type { SubmissionRecord } from '@/services/mock/world';

const SENT = ['submitted', 'in_review', 'accepted'];
const WEEK = ['Du', 'Se', 'Ch', 'Pa', 'Ju', 'Sh', 'Ya'];
const MONTHS = ['yanvar', 'fevral', 'mart', 'aprel', 'may', 'iyun', 'iyul', 'avgust', 'sentabr', 'oktabr', 'noyabr', 'dekabr'];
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
  const subs = useOrgSubmissions(campaign?.id, org?.id);
  const now = useNow(60_000);
  const notifications = useDb((s) => s.notifications);
  const [monthOffset, setMonthOffset] = useState(0);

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

  const formRows = subs
    .map((s) => ({ s, code: code(s), title: src.template(s.templateId)?.title ?? '', fill: fillRatio(src, s) }))
    .sort((a, b) => a.code.localeCompare(b.code, 'uz', { numeric: true }));

  const fillPct = formRows.length ? Math.round((formRows.reduce((a, r) => a + r.fill, 0) / formRows.length) * 100) : null;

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
            <Link href="/akm/statistics">
              <BarChart3 /> Statistika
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
          label="To'ldirilganlik"
          value={fillPct === null ? '—' : `${fillPct}%`}
          sub={`${subs.length} ta shakl bo'yicha`}
          icon={<PenLine />}
          progress={fillPct === null ? null : fillPct / 100}
          href="/akm/reports"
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
          label="Tuzatish kerak"
          value={returned.length}
          sub={returned.length ? 'qaytarilgan shakl' : "qaytarilgan shakl yo'q"}
          icon={<RotateCcw />}
          accent="amber"
          tone={returned.length ? 'warn' : undefined}
          href="/akm/reports"
        />
        <KpiCard
          label="Muddatgacha"
          value={dl ? (dl.overdue ? "O'tgan" : `${dl.days} kun`) : '—'}
          sub={deadline ? `${ddmm(deadline)} · ${hhmm(deadline)} gacha` : "faol hisobot yuborish yo'q"}
          icon={<CalendarClock />}
          tone={dl && dl.tone !== 'ok' ? 'warn' : undefined}
        />
      </div>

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
              <ul className="grid gap-x-8 gap-y-4 lg:grid-cols-2">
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
