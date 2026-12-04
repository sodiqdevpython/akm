'use client';

// Bildirishnomalar (barcha rollar uchun, Trendora «Notifications»): kunlar bo'yicha guruhlangan (Bugun / Kecha / sana),
// dumaloq ikonka avatari, qalin sarlavha, nisbiy vaqt, o'qilmaganlar — ko'k nuqta.

import { useMemo, useState } from 'react';
import { useRouter } from 'next/navigation';
import {
  AlarmClockOff,
  BadgeCheck,
  Bell,
  BellRing,
  CalendarClock,
  CheckCheck,
  CheckCircle2,
  ChevronRight,
  ClipboardCheck,
  Inbox,
  Megaphone,
  MessageSquare,
  MessageSquareText,
  RotateCcw,
  type LucideIcon,
} from 'lucide-react';
import type { AppNotification, Role } from '@/types';
import { cn } from '@/lib/utils';
import { FilterTabs } from '@/components/common/FilterTabs';
import { PageHeader } from '@/components/common/PageHeader';
import { EmptyState } from '@/components/common/states';
import { TONE, type Tone } from '@/components/common/badges';
import { useDb } from '@/services/store';
import { useCurrentOrg, useNow } from '@/services/hooks';
import { isMyNotification, notificationsApi } from '@/services/api';
import { fmtDate, fmtRelative, fmtTime } from '@/lib/format';

const KIND: Record<AppNotification['kind'], { label: string; icon: LucideIcon; tone: Tone }> = {
  campaign_published: { label: "Hisobot yuborish", icon: Megaphone, tone: 'blue' },
  deadline_soon: { label: 'Muddat', icon: CalendarClock, tone: 'amber' },
  deadline_missed: { label: 'Muddat', icon: AlarmClockOff, tone: 'rose' },
  report_returned: { label: 'Qaytarildi', icon: RotateCcw, tone: 'amber' },
  report_accepted: { label: 'Qabul qilindi', icon: CheckCircle2, tone: 'green' },
  justification_decided: { label: 'Izoh', icon: MessageSquareText, tone: 'violet' },
  profile_approved: { label: 'Profil', icon: BadgeCheck, tone: 'green' },
  report_received: { label: 'Yangi hisobot', icon: Inbox, tone: 'blue' },
  justification_received: { label: 'Izoh', icon: MessageSquare, tone: 'violet' },
  moderation_request: { label: 'Moderatsiya', icon: ClipboardCheck, tone: 'sky' },
  reminder: { label: 'Eslatma', icon: BellRing, tone: 'sky' },
};
const FALLBACK = { label: 'Xabar', icon: Bell, tone: 'slate' as Tone };

const ROLE_DESC: Record<Role, string> = {
  akm: "Hisobot yuborishlar, muddatlar va hisobotlaringiz bo'yicha qarorlar haqidagi xabarlar.",
  manager: "Yangi hisobotlar, izohlar va moderatsiya so'rovlari haqidagi xabarlar.",
  leader: "Tizimdagi muhim voqealar va yuborilgan hisobotlar haqidagi xabarlar.",
};

export function NotificationsList({ role }: { role: Role }) {
  const router = useRouter();
  const org = useCurrentOrg();
  const all = useDb((s) => s.notifications);
  const now = useNow(60_000);
  const [tab, setTab] = useState<'all' | 'unread'>('all');
  const mine = useMemo(() => all.filter((n) => isMyNotification(n, role, org?.id)), [all, role, org?.id]);
  const unreadCount = mine.filter((n) => !n.read).length;
  const list = tab === 'unread' ? mine.filter((n) => !n.read) : mine;

  // kunlar bo'yicha guruhlash (Toshkent vaqti bo'yicha sana — fmtDate orqali)
  const groups = useMemo(() => {
    const today = fmtDate(now.toISOString());
    const yesterday = fmtDate(new Date(now.getTime() - 86_400_000).toISOString());
    const out: { key: string; label: string; items: AppNotification[] }[] = [];
    for (const n of [...list].sort((a, b) => b.at.localeCompare(a.at))) {
      const d = fmtDate(n.at);
      const label = d === today ? 'Bugun' : d === yesterday ? 'Kecha' : d;
      const g = out.find((x) => x.key === d);
      if (g) g.items.push(n);
      else out.push({ key: d, label, items: [n] });
    }
    return out.map((g) => ({ ...g, today: g.key === today }));
  }, [list, now]);

  return (
    <div className="max-w-3xl space-y-5">
      <PageHeader
        title="Bildirishnomalar"
        description={ROLE_DESC[role]}
      />
      <section className="min-w-0 overflow-hidden rounded-2xl border bg-card shadow-[var(--shadow-card)]">
        <div className="flex min-h-[60px] flex-wrap items-center justify-between gap-3 border-b px-4 py-3 sm:px-5">
          <FilterTabs<'all' | 'unread'>
            value={tab}
            onValueChange={setTab}
            label="Bildirishnomalar filtri"
            options={[
              { value: 'all', label: 'Barchasi', count: mine.length, countClassName: 'bg-card' },
              { value: 'unread', label: "O'qilmagan", count: unreadCount, countClassName: unreadCount ? 'bg-primary text-white' : 'bg-card' },
            ]}
          />
          {unreadCount > 0 && (
            <button
              type="button"
              className="inline-flex h-8 items-center gap-1.5 rounded-[8px] px-2 text-[13.5px] font-semibold text-[var(--color-primary-hex)] transition-colors duration-150 outline-none hover:bg-[var(--color-primary-soft)] focus-visible:ring-3 focus-visible:ring-ring/30 sm:-mr-2"
              onClick={() => notificationsApi.markAllRead(mine.filter((n) => !n.read).map((n) => n.id))}
            >
              <CheckCheck className="size-4" /> <span className="hidden sm:inline">Barchasini o&apos;qilgan deb belgilash</span>
              <span className="sm:hidden">Hammasi o&apos;qildi</span>
            </button>
          )}
        </div>
        {list.length === 0 ? (
          <div className="p-4 sm:p-5">
            <EmptyState
              className="border-0"
              title={tab === 'unread' ? "O'qilmagan bildirishnoma yo'q" : "Bildirishnoma yo'q"}
              description={tab === 'unread' ? "Barcha xabarlar o'qilgan — ajoyib!" : "Yangi xabarlar paydo bo'lganda shu yerda ko'rinadi."}
              icon={tab === 'unread' ? <CheckCheck /> : <Bell />}
            />
          </div>
        ) : (
          <div>
            {groups.map((g) => (
              <div key={g.key} className="fade-in-up border-b last:border-b-0">
                <div className="flex items-center gap-2 border-b bg-[var(--color-subtle)] px-4 py-2 sm:px-5">
                  <h2 className="mono-label">{g.label}</h2>
                  <span className="ml-auto text-[12px] text-[var(--color-text-faint)] tabular">{g.items.length}</span>
                </div>
                <ul className="divide-y">
                  {g.items.map((n) => {
                    const k = KIND[n.kind] ?? FALLBACK;
                    const Icon = k.icon;
                    return (
                      <li key={n.id}>
                        <button
                          type="button"
                          className={cn(
                            'group relative flex w-full gap-3.5 px-4 py-4 text-left transition-colors duration-150 outline-none hover:bg-[var(--color-subtle)] focus-visible:bg-[var(--color-subtle)] focus-visible:ring-3 focus-visible:ring-ring/30 focus-visible:ring-inset sm:px-5',
                            // o'qilmagan — juda nozik ko'k fon (Trendora)
                            !n.read && 'bg-[color-mix(in_oklab,var(--color-primary-soft),transparent_45%)]',
                          )}
                          onClick={() => {
                            notificationsApi.markRead(n.id);
                            if (n.href) router.push(n.href);
                          }}
                        >
                          <span
                            className={cn(
                              'flex size-10 shrink-0 items-center justify-center rounded-full [&_svg]:size-[18px]',
                              n.read ? 'border bg-secondary text-muted-foreground' : TONE[k.tone],
                            )}
                          >
                            <Icon />
                          </span>
                          <span className="min-w-0 flex-1">
                            <span className="flex items-start gap-2">
                              <span className={cn('min-w-0 flex-1 text-[15px] leading-snug', n.read ? 'font-medium text-foreground/85' : 'font-semibold')}>{n.title}</span>
                              {!n.read ? (
                                <span className="mt-1.5 size-2 shrink-0 rounded-full bg-[var(--brand)]" aria-label="o'qilmagan" />
                              ) : (
                                n.href && <ChevronRight className="mt-0.5 size-4 shrink-0 text-[var(--color-text-faint)] transition group-hover:translate-x-0.5" />
                              )}
                            </span>
                            <span className="mt-1 block text-[13.5px] leading-relaxed text-muted-foreground">{n.body}</span>
                            <span className="mt-1.5 flex flex-wrap items-center gap-x-1.5 text-[12.5px] text-[var(--color-text-faint)]">
                              <span className="tabular" title={fmtDate(n.at)}>
                                {g.today ? fmtRelative(n.at, now) : fmtTime(n.at)}
                              </span>
                              <span>·</span>
                              <span>{k.label}</span>
                            </span>
                          </span>
                        </button>
                      </li>
                    );
                  })}
                </ul>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
