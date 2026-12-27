'use client';

// Ilova qobig'i (Trendora): oq sidebar — logotip, ⌘K qidiruv, bo'limlar, ko'k amal kartasi;
// yuqori panel — sahifa sarlavhasi, muddat chipi, dumaloq ikonka tugmalar, foydalanuvchi.

import { useEffect, useMemo, useState, type ReactNode } from 'react';
import Link from 'next/link';
import { usePathname, useRouter } from 'next/navigation';
import {
  ArrowRight,
  Bell,
  CalendarClock,
  Check,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  Globe,
  Inbox,
  LibraryBig,
  LogOut,
  Menu,
  Moon,
  RotateCcw,
  Search,
  Sun,
  Users,
} from 'lucide-react';
import type { Role } from '@/types';
import { cn } from '@/lib/utils';
import { Button } from '@/components/ui/button';
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu';
import { Sheet, SheetContent, SheetTitle } from '@/components/ui/sheet';
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip';
import { useT } from '@/lib/i18n/react';
import { ENABLED_LANGS } from '@/lib/i18n';
import { deadlineInfo, fmtDateTime, fmtRelative } from '@/lib/format';
import { periodShort } from '@/lib/periods';
import { useActiveCampaign, useCurrentOrg, useCurrentUser, useHydrated, useNow, useOrgActiveCampaign } from '@/services/hooks';
import { useDb, resetDemoData } from '@/services/store';
import { ROLE_HOME, useSession } from '@/services/session';
import { DEMO_LOGIN_ENABLED, logout } from '@/services/auth';
import { isServerMode } from '@/services/sync';
import { notificationsApi, effectiveDeadline, isMyNotification } from '@/services/api';
import { NAV, findNavItem } from './nav';
import { CommandPalette } from './CommandPalette';
import { PageSkeleton } from '@/components/common/states';
import { loginWithNext } from './nextPath';
import { guardedPush, runGuarded } from './navGuard';
import { DemoSwitcher, takeDemoTarget } from './DemoSwitcher';

export function AppShell({ role, children }: { role: Role; children: ReactNode }) {
  const hydrated = useHydrated();
  const router = useRouter();
  const session = useSession();
  const user = useCurrentUser();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [cmdOpen, setCmdOpen] = useState(false);
  const pathname = usePathname();

  useEffect(() => {
    if (!hydrated) return;
    // chuqur havola kirishdan keyin saqlanadi: /login?next=<joriy sahifa>
    const here = window.location.pathname + window.location.search;
    if (!session.userId || !user) router.replace(loginWithNext(here));
    else if (!session.role || !user.roles.includes(session.role)) router.replace(`/role?next=${encodeURIComponent(here)}`);
    // demo almashtirgich ekvivalent sahifani so'ragan bo'lsa — o'sha yerga, aks holda rol bosh sahifasiga
    else if (session.role !== role) router.replace(takeDemoTarget(session.role) ?? ROLE_HOME[session.role]);
  }, [hydrated, session.userId, session.role, role, router, user]);

  // hujjat sarlavhasi: "Bosh sahifa · AKM Monitoring"
  const t = useT();
  const navItem = findNavItem(role, pathname);
  const pageTitle = pageTitleFor(navItem ? t(navItem.label) : undefined, navItem?.href, pathname);
  useEffect(() => {
    const want = pageTitle ? `${pageTitle} · AKM Monitoring` : 'AKM Monitoring';
    const apply = () => {
      if (document.title !== want) document.title = want;
    };
    apply();
    // Next ildiz metadata'si (<title>AKM Monitoring</title>) gidratsiyadan keyin qayta yozilishi mumkin — kuzatib, tiklaymiz
    const mo = new MutationObserver(apply);
    mo.observe(document.head, { subtree: true, childList: true, characterData: true });
    return () => mo.disconnect();
  }, [pageTitle]);

  // ish maydoni ekranlarida (hisobot grid'i) sidebar avtomatik ikonka rejimida
  const workspace = /\/(reports|review)\/[^/]+$/.test(pathname);
  // pasport sahifalari — to'liq kenglikda, menyu esa boshqa sahifalardagidek qoladi
  const wide = workspace || /^\/(manager|leader|akm)\/organizations$|^\/akm\/profile$/.test(pathname);
  const [openHere, setOpenHere] = useState(false);
  const [lastPath, setLastPath] = useState(pathname);
  if (lastPath !== pathname) {
    setLastPath(pathname);
    setMobileOpen(false);
    setOpenHere(false);
  }

  // aylantiriladigan konteyner — <main> (oyna emas): Next faqat oyna scroll'ini tiklaydi, shuning uchun yangi sahifa
  // oldingi sahifaning scroll joyidan ochilib qolmasligi uchun tepaga qaytaramiz
  useEffect(() => {
    document.getElementById('app-main')?.scrollTo({ top: 0 });
  }, [pathname]);

  const ok = hydrated && user && session.role === role && user.roles.includes(role);
  const collapsed = workspace ? !openHere : session.sidebarCollapsed;
  const toggle = () => {
    if (!window.matchMedia('(min-width: 1024px)').matches) setMobileOpen(true);
    else if (workspace) setOpenHere((o) => !o);
    else session.toggleSidebar();
  };

  if (!hydrated) {
    // SSR va birinchi mijoz renderi bir xil bo'lishi uchun — ma'lumotsiz skelet
    return (
      <div className="flex h-dvh overflow-hidden bg-background">
        <aside className="hidden w-[272px] shrink-0 border-r bg-sidebar lg:block" />
        <div className="flex min-w-0 flex-1 flex-col">
          <div className="px-4 md:px-6 lg:px-8">
            <header className="h-16 border-b lg:h-[72px]" />
          </div>
          <main className="flex-1 px-4 py-6 md:px-6 lg:px-8">
            <PageSkeleton />
          </main>
        </div>
      </div>
    );
  }

  return (
    <div className="flex h-dvh overflow-hidden bg-background">
      <a
        href="#app-main"
        className="sr-only z-[100] rounded-[10px] bg-primary px-4 py-2.5 text-[14px] font-semibold text-primary-foreground shadow-[var(--shadow-pop)] focus:not-sr-only focus:fixed focus:top-3 focus:left-3 focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:outline-none"
      >
        Asosiy kontentga o&apos;tish
      </a>
      <aside
        aria-label="Asosiy menyu"
        data-shell-chrome
        className={cn(
          'hidden h-full shrink-0 border-r bg-sidebar text-sidebar-foreground transition-[width] duration-200 lg:block',
          collapsed ? 'w-[80px]' : 'w-[272px]',
        )}
      >
        <SidebarContent role={role} collapsed={collapsed} onToggle={toggle} onSearch={() => setCmdOpen(true)} />
      </aside>
      <Sheet open={mobileOpen} onOpenChange={setMobileOpen}>
        <SheetContent side="left" className="w-[288px] bg-sidebar p-0 text-sidebar-foreground">
          <SheetTitle className="sr-only">Menyu</SheetTitle>
          <SidebarContent role={role} collapsed={false} onSearch={() => setCmdOpen(true)} />
        </SheetContent>
      </Sheet>
      <div className="flex min-h-0 min-w-0 flex-1 flex-col">
        <Topbar role={role} onMenu={() => setMobileOpen(true)} onSearch={() => setCmdOpen(true)} />
        {/* ish maydoni ekranlari (grid, pasportlar) — to'liq kenglik; qolganlari markazlashgan konteynerda */}
        <main id="app-main" tabIndex={-1} data-workspace={wide || undefined} className={cn('min-h-0 outline-none min-w-0 flex-1 overflow-y-auto p-4 md:p-6', !wide && 'lg:px-8 lg:pt-6 lg:pb-10')}>
          {wide ? ok ? children : <PageSkeleton /> : <div className="mx-auto w-full max-w-[1440px]">{ok ? children : <PageSkeleton />}</div>}
        </main>
      </div>
      <CommandPalette role={role} open={cmdOpen} onOpenChange={setCmdOpen} />
    </div>
  );
}

function useBadgeCounts(role: Role) {
  const org = useCurrentOrg();
  const notifications = useDb((s) => s.notifications);
  const moderation = useDb((s) => s.moderation);
  const submissions = useDb((s) => s.submissions);
  return useMemo(() => {
    const myNotes = notifications.filter((n) => isMyNotification(n, role, org?.id));
    const unread = myNotes.filter((n) => !n.read).length;
    let inbox = 0;
    let returned = 0;
    for (const s of Object.values(submissions)) {
      if (role === 'manager' && (s.status === 'submitted' || s.status === 'in_review')) inbox++;
      if (role === 'akm' && s.orgId === org?.id && s.status === 'returned') returned++;
    }
    return { notifications: unread, inbox, returned, moderation: moderation.filter((m) => m.status === 'pending').length };
  }, [notifications, moderation, submissions, role, org?.id]);
}

function initials(name?: string) {
  return (name ?? '')
    .split(' ')
    .slice(0, 2)
    .map((p) => p[0])
    .join('');
}

const ROLE_LABEL: Record<Role, string> = { akm: 'AKM paneli', manager: 'Boshqaruvchi', leader: 'Rahbar' };

function SidebarContent({ role, collapsed, onToggle, onSearch }: { role: Role; collapsed: boolean; onToggle?: () => void; onSearch: () => void }) {
  const t = useT();
  const pathname = usePathname();
  const session = useSession();
  const router = useRouter();
  const org = useCurrentOrg();
  const counts = useBadgeCounts(role);

  return (
    <div className="flex h-full flex-col">
      {/* brend + yig'ish tugmasi */}
      <div className={cn('flex h-[72px] shrink-0 items-center gap-2 border-b px-5', collapsed && 'flex-col justify-center gap-0 px-0')}>
        <Link href={ROLE_HOME[role]} aria-label="AKM Monitoring — bosh sahifa" className={cn('flex min-w-0 flex-1 items-center gap-2.5 rounded-full', focusRing, collapsed && 'flex-none')}>
          <span className="brand-grad flex size-9 shrink-0 items-center justify-center rounded-full shadow-[0_2px_6px_-1px_rgb(37_99_235/0.45)]">
            <LibraryBig className="size-[18px]" strokeWidth={2.2} />
          </span>
          {!collapsed && (
            <span className="min-w-0 leading-tight">
              <span className="block truncate text-[18px] font-semibold tracking-[-0.02em]">AKM Monitoring</span>
            </span>
          )}
        </Link>
        {onToggle && !collapsed && (
          <button onClick={onToggle} aria-label="Menyuni yig'ish" className={cn('flex size-7 shrink-0 items-center justify-center rounded-lg border bg-card text-muted-foreground shadow-[var(--shadow-xs)] transition hover:text-foreground', focusRing)}>
            <ChevronLeft className="size-4" />
          </button>
        )}
      </div>
      {onToggle && collapsed && (
        <div className="flex justify-center pt-3">
          <button onClick={onToggle} aria-label="Menyuni ochish" className={cn('flex size-7 items-center justify-center rounded-lg border bg-card text-muted-foreground shadow-[var(--shadow-xs)] transition hover:text-foreground', focusRing)}>
            <ChevronRight className="size-4" />
          </button>
        </div>
      )}

      <div className={cn('flex min-h-0 flex-1 flex-col px-4 pt-5 pb-4', collapsed && 'items-center px-3 pt-3')}>
        {/* qidiruv */}
        {!collapsed ? (
          <button
            onClick={onSearch}
            className={cn('flex h-10 w-full shrink-0 items-center gap-2.5 rounded-[10px] border border-input bg-card px-3 text-[14px] text-[var(--color-text-faint)] shadow-[var(--shadow-xs)] transition hover:border-[color-mix(in_oklab,var(--input),var(--foreground)_15%)]', focusRing)}
          >
            <Search className="size-[18px] shrink-0" />
            <span className="flex-1 truncate text-left">{t('common.searchNav')}</span>
            <span className="flex gap-1">
              <kbd className="flex size-5 items-center justify-center rounded-[5px] bg-secondary text-[11px] font-medium text-muted-foreground">⌘</kbd>
              <kbd className="flex size-5 items-center justify-center rounded-[5px] bg-secondary text-[11px] font-medium text-muted-foreground">K</kbd>
            </span>
          </button>
        ) : (
          <Tooltip>
            <TooltipTrigger asChild>
              <button onClick={onSearch} aria-label={t('common.searchNav')} className={cn('flex size-10 shrink-0 items-center justify-center rounded-[10px] text-muted-foreground transition hover:bg-secondary hover:text-foreground', focusRing)}>
                <Search className="size-5" strokeWidth={1.75} />
              </button>
            </TooltipTrigger>
            <TooltipContent side="right">{t('common.searchNav')} · ⌘K</TooltipContent>
          </Tooltip>
        )}

        <nav aria-label="Bo'limlar" className={cn('-mx-4 mt-5 min-h-0 flex-1 space-y-5 overflow-y-auto px-4', collapsed && 'mx-0 mt-2 w-full px-0')}>
          {NAV[role].map((sec, i) => (
            <div key={i}>
              {!collapsed && <div className="mb-1.5 px-3 text-[13px] text-[var(--color-text-faint)]">{sec.label ? t(sec.label) : ROLE_LABEL[role]}</div>}
              {collapsed && i > 0 && <div className="mx-3 mb-3 border-t" />}
              <ul className="space-y-0.5">
                {sec.items
                  .filter((it) => !it.onlyRegional || org?.level === 'region')
                  .map((it) => {
                    const active = pathname === it.href || pathname.startsWith(it.href + '/');
                    const count = it.badge ? counts[it.badge] : 0;
                    const link = (
                      <Link
                        href={it.href}
                        aria-current={active ? 'page' : undefined}
                        aria-label={collapsed ? (count > 0 ? `${t(it.label)} (${count})` : t(it.label)) : undefined}
                        className={cn(
                          'group/nav relative flex h-10 items-center gap-3 rounded-[10px] px-3 text-[15px] font-medium tracking-[-0.01em] transition-colors',
                          focusRing,
                          'focus-visible:ring-inset',
                          active ? 'bg-secondary text-[var(--color-primary-hex)]' : 'text-foreground hover:bg-secondary',
                          collapsed && 'justify-center px-0',
                        )}
                      >
                        {active && !collapsed && <span className="absolute top-2 bottom-2 -left-4 w-[3px] rounded-r-full bg-[var(--brand)]" aria-hidden />}
                        <it.icon className={cn('size-5 shrink-0', active ? 'text-[var(--color-primary-hex)]' : 'text-muted-foreground group-hover/nav:text-foreground')} strokeWidth={1.75} />
                        {!collapsed && <span className="flex-1 truncate">{t(it.label)}</span>}
                        {count > 0 &&
                          (collapsed ? (
                            <span className={cn('absolute top-1.5 right-2 size-2 rounded-full ring-2 ring-sidebar', it.badge === 'returned' ? 'bg-[var(--status-mid)]' : 'bg-[var(--brand)]')} />
                          ) : (
                            <span
                              className={cn(
                                'flex h-5 min-w-5 items-center justify-center rounded-full px-1.5 text-[11px] font-semibold tabular',
                                it.badge === 'returned' ? 'bg-[var(--tone-amber-bg)] text-[var(--tone-amber-fg)]' : 'bg-primary text-primary-foreground',
                              )}
                            >
                              {count > 999 ? '999+' : count}
                            </span>
                          ))}
                      </Link>
                    );
                    return (
                      <li key={it.href}>
                        {collapsed ? (
                          <Tooltip>
                            <TooltipTrigger asChild>{link}</TooltipTrigger>
                            <TooltipContent side="right">{t(it.label)}</TooltipContent>
                          </Tooltip>
                        ) : (
                          link
                        )}
                      </li>
                    );
                  })}
              </ul>
            </div>
          ))}
        </nav>

        {collapsed ? (
          <div className="mt-3 flex flex-col items-center gap-1 border-t pt-3">
            <Tooltip>
              <TooltipTrigger asChild>
                <button onClick={() => session.setTheme(session.theme === 'dark' ? 'light' : 'dark')} aria-label="Mavzu" className={cn('flex size-10 items-center justify-center rounded-[10px] text-muted-foreground transition hover:bg-secondary hover:text-foreground', focusRing)}>
                  {session.theme === 'dark' ? <Sun className="size-5" strokeWidth={1.75} /> : <Moon className="size-5" strokeWidth={1.75} />}
                </button>
              </TooltipTrigger>
              <TooltipContent side="right">{session.theme === 'dark' ? "Yorug' rejim" : "Qorong'i rejim"}</TooltipContent>
            </Tooltip>
            <Tooltip>
              <TooltipTrigger asChild>
                <button
                  onClick={() => runGuarded(() => void logout().then(() => router.push('/login')))}
                  aria-label={t('common.logout')}
                  className={cn('flex size-10 items-center justify-center rounded-[10px] text-[var(--color-primary-hex)] transition hover:bg-[var(--color-primary-soft)]', focusRing)}
                >
                  <LogOut className="size-5" strokeWidth={1.75} />
                </button>
              </TooltipTrigger>
              <TooltipContent side="right">{t('common.logout')}</TooltipContent>
            </Tooltip>
          </div>
        ) : (
          <PromoCard role={role} inbox={counts.inbox} />
        )}
      </div>
    </div>
  );
}

/** Sidebar pastidagi ko'k karta (Trendora "Upgrade to Premium" o'rnida) — rolning asosiy amali */
function PromoCard({ role, inbox }: { role: Role; inbox: number }) {
  const org = useCurrentOrg();
  const campaign = useOrgActiveCampaign(role === 'akm' ? org?.id : null);
  const now = useNow(60_000);
  let title: string;
  let body: string;
  let cta: string;
  let href: string;
  if (role === 'akm') {
    if (campaign && campaign.status === 'published' && org) {
      const dl = deadlineInfo(effectiveDeadline(campaign, org.id), now);
      title = `${periodShort(campaign.period)} hisoboti`;
      body = dl.overdue ? dl.label : `Topshirish muddatigacha ${dl.label.replace(' qoldi', '')} qoldi.`;
      cta = "Hisobotni to'ldirish";
    } else {
      title = 'Hisobotlarim';
      body = "Faol hisobot yuborish yo'q — yuborilgan hisobotlarni ko'ring.";
      cta = "Ko'rish";
    }
    href = '/akm/reports';
  } else if (role === 'manager') {
    if (inbox > 0) {
      title = 'Kelgan hisobotlar';
      body = `${inbox} ta hisobot ko'rib chiqilishini kutmoqda.`;
      cta = "Ko'rib chiqish";
      href = '/manager/inbox';
    } else {
      title = "Yangi hisobot yuborish";
      body = "Hisobot yig'ish uchun yangi hisobot yuborish tayyorlang.";
      cta = "Hisobot yuborish yaratish";
      href = '/manager/campaigns/new';
    }
  } else {
    title = 'Hisobot eksporti';
    body = "Respublika bo'yicha jamlanmani Excel'da yuklab oling.";
    cta = 'Eksport';
    href = '/leader/exports';
  }
  return (
    <div className="brand-grad relative mt-4 shrink-0 overflow-hidden rounded-2xl p-4 text-center shadow-[0_8px_20px_-8px_rgb(37_99_235/0.55)]">
      <span className="pointer-events-none absolute -top-10 -right-8 size-28 rounded-full bg-white/10" aria-hidden />
      <span className="pointer-events-none absolute -bottom-12 -left-10 size-28 rounded-full bg-white/[0.07]" aria-hidden />
      <div className="relative text-[17px] leading-snug font-semibold tracking-[-0.01em]">{title}</div>
      <div className="relative mt-1 text-[13px] leading-snug text-white/85">{body}</div>
      <Link
        href={href}
        className={cn('relative mt-3.5 flex h-10 items-center justify-center gap-1.5 rounded-[10px] bg-white text-[14px] font-semibold text-[var(--brand)] shadow-[0_1px_2px_rgb(0_0_0/0.08)] transition hover:bg-white/90 focus-visible:ring-3 focus-visible:ring-white/60 focus-visible:outline-none dark:text-[#2563eb]')}
      >
        {cta} <ArrowRight className="size-4" />
      </Link>
    </div>
  );
}

/** Menyuda yo'q tafsilot sahifalari uchun sarlavha */
function detailTitle(pathname: string): string {
  if (pathname.includes('/regions/')) return 'Hudud';
  if (pathname.includes('/orgs/')) return 'Tashkilot';
  if (pathname.includes('/review/')) return "Ko'rib chiqish";
  if (pathname.includes('/reports/')) return 'Hisobot';
  if (pathname.includes('/campaigns/new')) return "Yangi hisobot yuborish";
  if (pathname.includes('/campaigns/')) return "Hisobot yuborish monitoringi";
  return '';
}

/** Sahifa nomi: menyu bandi yoki (tafsilot sahifasida) tafsilot nomi */
function pageTitleFor(navLabel: string | undefined, navHref: string | undefined, pathname: string): string {
  if (navLabel && navHref === pathname) return navLabel;
  return detailTitle(pathname) || navLabel || '';
}

/** Joriy e'lon va muddat chipi (Trendora "Last updated" chipi uslubida) */
function PeriodChip({ role }: { role: Role }) {
  const org = useCurrentOrg();
  const active = useActiveCampaign();
  const orgCampaign = useOrgActiveCampaign(role === 'akm' ? org?.id : null);
  const campaign = role === 'akm' ? orgCampaign : active;
  const now = useNow(60_000);
  if (!campaign || campaign.status !== 'published') return null;
  const deadline = role === 'akm' && org ? effectiveDeadline(campaign, org.id) : campaign.deadline;
  const dl = deadlineInfo(deadline, now);
  const href = role === 'akm' ? '/akm/reports' : role === 'manager' ? `/manager/campaigns/${campaign.id}` : '/leader/dashboard';
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <Link href={href} className={cn('inline-flex h-10 items-center gap-2 rounded-[10px] border border-input bg-card px-3 text-[13.5px] font-medium whitespace-nowrap shadow-[var(--shadow-xs)] transition hover:bg-secondary', focusRing)}>
          <CalendarClock className="size-4 text-muted-foreground" />
          <span className="hidden text-muted-foreground xl:inline">{periodShort(campaign.period)}:</span>
          <span className={cn('tabular', dl.tone === 'soon' && 'text-[var(--tone-amber-fg)]', dl.tone === 'overdue' && 'text-[var(--color-error)]')}>{dl.label}</span>
          <span className={cn('size-2 rounded-full', dl.tone === 'ok' ? 'bg-[var(--status-good)]' : dl.tone === 'soon' ? 'bg-[var(--status-mid)]' : 'bg-[var(--color-error)]')} />
        </Link>
      </TooltipTrigger>
      <TooltipContent>
        {campaign.title} · muddat {fmtDateTime(deadline)}
      </TooltipContent>
    </Tooltip>
  );
}

const focusRing = 'focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:outline-none';
const circleBtn = cn(
  'relative flex size-10 shrink-0 items-center justify-center rounded-full border border-input bg-card text-muted-foreground shadow-[var(--shadow-xs)] transition hover:bg-secondary hover:text-foreground',
  focusRing,
);

function Topbar({ role, onMenu, onSearch }: { role: Role; onMenu: () => void; onSearch: () => void }) {
  const t = useT();
  const router = useRouter();
  const pathname = usePathname();
  const session = useSession();
  const user = useCurrentUser();
  const org = useCurrentOrg();
  const now = useNow(60_000);
  const notifications = useDb((s) => s.notifications);
  const mine = useMemo(() => notifications.filter((n) => isMyNotification(n, role, org?.id)).slice(0, 8), [notifications, role, org?.id]);
  const unread = mine.filter((n) => !n.read).length;
  const counts = useBadgeCounts(role);
  const item = findNavItem(role, pathname);
  const currentLang = ENABLED_LANGS.find((l) => l.id === session.lang) ?? ENABLED_LANGS[0];

  return (
    <div data-shell-chrome className="z-30 shrink-0 bg-background px-4 md:px-6 lg:px-8">
      <header className="flex h-16 items-center gap-3 border-b lg:h-[72px]">
        <button onClick={onMenu} className={cn(circleBtn, 'rounded-[10px] lg:hidden')} aria-label="Menyu">
          <Menu className="size-[18px]" />
        </button>
        {/* sarlavha emas (h1 sahifaning o'zida): bo'lim nomi, tafsilot sahifalarida — "Bo'lim / Sahifa" yo'li */}
        {item && item.href !== pathname && detailTitle(pathname) ? (
          <nav aria-label="Joylashuv" className="min-w-0">
            <ol className="flex min-w-0 items-center gap-1.5 text-[17px] font-semibold tracking-[-0.02em] sm:text-[18px] md:text-[20px]">
              <li className="min-w-0 shrink truncate max-sm:hidden">
                <Link href={item.href} className="rounded-md text-muted-foreground transition-colors hover:text-foreground focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:outline-none">
                  {t(item.label)}
                </Link>
              </li>
              <li aria-hidden className="shrink-0 text-[var(--color-text-faint)] max-sm:hidden">
                /
              </li>
              <li aria-current="page" className="min-w-0 truncate">
                {detailTitle(pathname)}
              </li>
            </ol>
          </nav>
        ) : (
          <div className="min-w-0 truncate text-[17px] font-semibold tracking-[-0.02em] sm:text-[18px] md:text-[20px]">{pageTitleFor(item ? t(item.label) : undefined, item?.href, pathname)}</div>
        )}
        <div className="ml-auto flex shrink-0 items-center gap-2 md:gap-2.5">
          {/* taqdimot: persona almashtirish va demo tiklash (NEXT_PUBLIC_DEMO=0 bo'lsa yashirin) */}
          <DemoSwitcher role={role} />
          <span className="hidden md:contents">
            <PeriodChip role={role} />
          </span>
          {/* telefonda qidiruv menyu ichida (sarlavhaga joy qolsin) */}
          <button onClick={onSearch} aria-label={t('common.searchNav')} className={cn(circleBtn, 'max-sm:hidden lg:hidden')}>
            <Search className="size-[18px]" />
          </button>
          <span className="hidden sm:contents">
            <Tooltip>
              <TooltipTrigger asChild>
                <button onClick={() => session.setTheme(session.theme === 'dark' ? 'light' : 'dark')} className={circleBtn} aria-label="Mavzu">
                  {session.theme === 'dark' ? <Sun className="size-[18px]" /> : <Moon className="size-[18px]" />}
                </button>
              </TooltipTrigger>
              <TooltipContent>{session.theme === 'dark' ? "Yorug' rejim" : "Qorong'i rejim"}</TooltipContent>
            </Tooltip>
            {ENABLED_LANGS.length > 1 && (
            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <button className={circleBtn} aria-label={t('common.language')}>
                  <Globe className="size-[18px]" />
                </button>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="end" className="w-44">
                <DropdownMenuLabel className="text-xs font-normal text-muted-foreground">{t('common.language')}</DropdownMenuLabel>
                {ENABLED_LANGS.map((l) => (
                  <DropdownMenuItem key={l.id} onClick={() => session.setLang(l.id)}>
                    {l.label}
                    {l.id === currentLang?.id && <Check className="ml-auto size-4 text-[var(--color-primary-hex)]" />}
                  </DropdownMenuItem>
                ))}
              </DropdownMenuContent>
            </DropdownMenu>
            )}
          </span>
          {role === 'manager' && (
            <Tooltip>
              <TooltipTrigger asChild>
                <button onClick={() => guardedPush(router, '/manager/inbox')} className={cn(circleBtn, 'max-sm:hidden')} aria-label="Kelgan hisobotlar">
                  <Inbox className="size-[18px]" />
                  {counts.inbox > 0 && <span className="absolute top-2 right-2 size-2 rounded-full bg-[var(--brand)] ring-2 ring-card" />}
                </button>
              </TooltipTrigger>
              <TooltipContent>Kelgan hisobotlar</TooltipContent>
            </Tooltip>
          )}
          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <button className={circleBtn} aria-label={t('nav.notifications')}>
                <Bell className="size-[18px]" />
                {unread > 0 && <span className="absolute top-2 right-2.5 size-2 rounded-full bg-[var(--brand)] ring-2 ring-card" />}
              </button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end" className="w-[400px] max-w-[calc(100vw-2rem)] p-0">
              <div className="flex items-center justify-between border-b px-5 py-4">
                <span className="text-[18px] font-semibold tracking-[-0.01em]">
                  {t('nav.notifications')}
                  {unread > 0 && <span className="ml-2 inline-flex h-5 min-w-5 items-center justify-center rounded-full bg-primary px-1.5 align-middle text-[11px] text-white tabular">{unread}</span>}
                </span>
              </div>
              <div className="max-h-[440px] overflow-y-auto p-1.5">
                {mine.length === 0 && <div className="p-8 text-center text-sm text-muted-foreground">Bildirishnoma yo&apos;q</div>}
                {mine.map((n) => (
                  <DropdownMenuItem
                    key={n.id}
                    className="flex items-start gap-3 rounded-xl px-3 py-3"
                    onClick={() => {
                      notificationsApi.markRead(n.id);
                      if (n.href) guardedPush(router, n.href);
                    }}
                  >
                    <span className="mt-0.5 flex size-9 shrink-0 items-center justify-center rounded-full border bg-secondary text-muted-foreground">
                      <Bell className="size-4" />
                    </span>
                    <span className="min-w-0 flex-1">
                      <span className="flex items-start gap-2">
                        <span className={cn('min-w-0 flex-1 text-[14px] leading-snug', !n.read ? 'font-semibold' : 'font-medium')}>{n.title}</span>
                        {!n.read && <span className="mt-1.5 size-2 shrink-0 rounded-full bg-[var(--brand)]" />}
                      </span>
                      <span className="mt-0.5 line-clamp-2 block text-[13px] leading-snug text-muted-foreground">{n.body}</span>
                      <span className="mt-1 block text-[12px] text-[var(--color-text-faint)]">{fmtRelative(n.at, now)}</span>
                    </span>
                  </DropdownMenuItem>
                ))}
              </div>
              <div className="flex items-center justify-between gap-3 border-t px-5 py-3.5">
                <button className={cn('text-[14px] font-semibold text-[var(--color-primary-hex)] hover:underline', focusRing)} onClick={() => notificationsApi.markAllRead(notifications.filter((n) => !n.read && isMyNotification(n, role, org?.id)).map((n) => n.id))}>
                  Barchasini o&apos;qilgan
                </button>
                <Button size="sm" onClick={() => guardedPush(router, `/${role}/notifications`)}>
                  Barchasini ko&apos;rish
                </Button>
              </div>
            </DropdownMenuContent>
          </DropdownMenu>
          <span className="mx-0.5 hidden h-8 w-px bg-border xl:block" />
          {/* foydalanuvchi */}
          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <button className={cn('flex items-center gap-2.5 rounded-full text-left transition hover:opacity-85 xl:pr-1', focusRing)} aria-label={`Foydalanuvchi menyusi — ${user?.fullName ?? ''}`}>
                <span className="flex size-10 shrink-0 items-center justify-center rounded-full bg-[var(--color-primary-soft)] text-[13px] font-semibold text-[var(--color-primary-hex)] ring-2 ring-card">{initials(user?.fullName)}</span>
                {/* ism — keng ekranda; 1024–1279 da sarlavha qisqarmasligi uchun faqat avatar */}
                <span className="hidden min-w-0 leading-tight xl:block">
                  <span className="block max-w-40 truncate text-[14px] font-semibold">{user?.fullName.split(' ').slice(0, 2).join(' ')}</span>
                  <span className="block max-w-40 truncate text-[12.5px] text-muted-foreground">{role === 'akm' && org ? org.shortName : t(`role.${role}`)}</span>
                </span>
                <ChevronDown className="hidden size-4 text-muted-foreground xl:block" />
              </button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end" className="w-72">
              <DropdownMenuLabel className="flex items-center gap-2.5 py-2">
                <span className="flex size-10 items-center justify-center rounded-full bg-[var(--color-primary-soft)] text-xs font-semibold text-[var(--color-primary-hex)]">{initials(user?.fullName)}</span>
                <span className="min-w-0">
                  <span className="block truncate text-sm font-semibold">{user?.fullName}</span>
                  <span className="block truncate text-xs font-normal text-muted-foreground">{user?.position}</span>
                </span>
              </DropdownMenuLabel>
              {user && user.roles.length > 1 && (
                <DropdownMenuItem onClick={() => guardedPush(router, '/role')}>
                  <Users /> Rolni almashtirish
                </DropdownMenuItem>
              )}
              <DropdownMenuSeparator />
              <DropdownMenuItem className="sm:hidden" onClick={() => session.setTheme(session.theme === 'dark' ? 'light' : 'dark')}>
                {session.theme === 'dark' ? <Sun /> : <Moon />} {session.theme === 'dark' ? "Yorug' rejim" : "Qorong'i rejim"}
              </DropdownMenuItem>
              {/* demo rejimida persona almashtirish va tiklash — yuqori paneldagi "Demo" tugmasida (DemoSwitcher) */}
              {!DEMO_LOGIN_ENABLED && !isServerMode() && (
                <DropdownMenuItem onClick={() => runGuarded(resetDemoData)}>
                  <RotateCcw /> {t('common.resetDemo')}
                </DropdownMenuItem>
              )}
              <DropdownMenuItem variant="destructive" onClick={() => runGuarded(() => void logout().then(() => router.push('/login')))}>
                <LogOut /> {t('common.logout')}
              </DropdownMenuItem>
            </DropdownMenuContent>
          </DropdownMenu>
        </div>
      </header>
    </div>
  );
}
