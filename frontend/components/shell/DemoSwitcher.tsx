'use client';

// Taqdimot (demo) boshqaruvi: yuqori paneldagi "Demo · …" tugmasi — 4 ta demo personaga bir bosishda o'tish
// (ekvivalent sahifaga: AKM hisoboti ↔ boshqaruvchi ko'rib chiqishi ↔ rahbar ko'rinishi), Alt+1…4 tezkor tugmalari
// va demo ma'lumotni tiklash. NEXT_PUBLIC_DEMO=0 bo'lsa ko'rsatilmaydi.

import { useCallback, useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';
import { Check, Presentation, RotateCcw } from 'lucide-react';
import { toast } from 'sonner';
import type { Role } from '@/types';
import { cn } from '@/lib/utils';
import { Popover, PopoverContent, PopoverTrigger } from '@/components/ui/popover';
import { ConfirmDialog } from '@/components/constructor/ConfirmDialog';
import { useDb, resetDemoData } from '@/services/store';
import { ROLE_HOME, useSession } from '@/services/session';
import { DEMO_LOGIN_ENABLED, loginDemo } from '@/services/auth';
import { isServerMode, resetServerDemo } from '@/services/sync';
import { isMyNotification } from '@/services/visibility';
import { runGuarded } from './navGuard';

export interface DemoPersona {
  key: string;
  /** pill'dagi qisqa nom */
  short: string;
  label: string;
  sub: string;
  userId: string;
  role: Role;
}

export const DEMO_PERSONAS: DemoPersona[] = [
  { key: '1', short: 'Rahbar', label: 'Rahbar', sub: 'Milliy kutubxona rahbariyati', userId: 'u-leader', role: 'leader' },
  { key: '2', short: 'Boshqaruvchi', label: 'Boshqaruvchi', sub: "Hisobotlarni qabul qiluvchi mas'ul xodim", userId: 'u-manager', role: 'manager' },
  { key: '3', short: 'Namangan AKM', label: 'Nodirabegim AKM', sub: 'Viloyat AKM (Namangan)', userId: 'u-nodirabegim', role: 'akm' },
  { key: '4', short: 'Kosonsoy TAKM', label: 'Kosonsoy TAKM', sub: 'Tuman AKM (Namangan vil.)', userId: 'u-kosonsoy', role: 'akm' },
];

const ROLE_TONE: Record<Role, string> = {
  leader: 'bg-[var(--tone-blue-bg)] text-[var(--tone-blue-fg)]',
  manager: 'bg-[var(--tone-violet-bg)] text-[var(--tone-violet-fg)]',
  akm: 'bg-[var(--tone-green-bg)] text-[var(--tone-green-fg)]',
};

/* ───────────── rol almashganda ochiladigan sahifa ───────────── */

// Rol o'zgarganda eski rol qobig'i (AppShell) yangi rol bosh sahifasiga yo'naltiradi — shu yerda kutilayotgan
// manzil saqlanadi va qobiq uni bosh sahifa o'rniga ishlatadi.
let pendingTarget: { role: Role; href: string } | null = null;

/** AppShell: rol mos kelmay qolganda — demo almashtirgich so'ragan sahifa (bo'lsa) */
export function takeDemoTarget(role: Role): string | null {
  const t = pendingTarget;
  pendingTarget = null;
  return t && t.role === role ? t.href : null;
}

const SUB_PAGE = /^\/(?:akm\/reports|manager\/review|leader\/reports)\/([^/?#]+)$/;

/** Yaqinda (shu taqdimot davomida) persona uchun kelgan bildirishnoma — rol almashganda "voqea joyi"ga olib boradi */
const FRESH_NOTE_MS = 5 * 60_000;

/**
 * Joriy sahifaning boshqa persona uchun ekvivalenti:
 *  1) hisobot sahifasi (AKM / ko'rib chiqish / rahbar) → o'sha hisobot shu rolda (AKM — faqat o'z tashkilotiniki);
 *  2) aks holda — personaga yaqinda kelgan o'qilmagan bildirishnoma havolasi (masalan, "Hisobot qaytarildi");
 *  3) AKM uchun — shu e'londagi shu shakl (o'z hisoboti); bo'lim ekvivalenti yoki rol bosh sahifasi.
 */
export function demoTargetFor(pathname: string, persona: DemoPersona): string {
  const st = useDb.getState();
  const orgId = st.users.find((u) => u.id === persona.userId)?.orgId;
  const m = SUB_PAGE.exec(pathname);
  const sub = m ? st.submissions[decodeURIComponent(m[1])] : undefined;
  if (sub) {
    if (persona.role === 'manager') return `/manager/review/${sub.id}`;
    if (persona.role === 'leader') return `/leader/reports/${sub.id}`;
    if (sub.orgId === orgId) return `/akm/reports/${sub.id}`;
  }
  const now = Date.now();
  // faqat aniq hisobotga olib boradigan (amal natijasidagi) bildirishnomalar — umumiy eslatmalar emas
  const note = st.notifications.find((n) => !n.read && n.href && SUB_PAGE.test(n.href) && isMyNotification(n, persona.role, orgId) && now - new Date(n.at).getTime() < FRESH_NOTE_MS);
  if (note?.href) return note.href;
  if (sub) {
    // boshqa tashkilot — shu e'londagi shu shakl (personaning o'z hisoboti)
    const twin = Object.values(st.submissions).find((s) => s.orgId === orgId && s.campaignId === sub.campaignId && s.templateId === sub.templateId);
    return twin ? `/akm/reports/${twin.id}` : '/akm/reports';
  }
  if (/\/notifications$/.test(pathname)) return `/${persona.role}/notifications`;
  if (persona.role === 'akm' && /^\/(manager\/inbox|akm\/reports)/.test(pathname)) return '/akm/reports';
  if (persona.role === 'manager' && /^\/(akm\/reports|manager\/inbox)/.test(pathname)) return '/manager/inbox';
  return ROLE_HOME[persona.role];
}

const RESET_FLAG = 'akm-demo-reset';

/* ───────────── komponent ───────────── */

export function DemoSwitcher({ role }: { role: Role }) {
  const router = useRouter();
  const userId = useSession((s) => s.userId);
  const users = useDb((s) => s.users);
  const [open, setOpen] = useState(false);
  const [resetOpen, setResetOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const current = DEMO_PERSONAS.find((p) => p.userId === userId && p.role === role);
  // server rejimida tiklash barcha foydalanuvchilarga ta'sir qiladi — faqat boshqaruvchi
  const canReset = !isServerMode() || role === 'manager';

  const switchTo = useCallback(
    (p: DemoPersona) => {
      setOpen(false);
      const s = useSession.getState();
      if (s.userId === p.userId && s.role === p.role) return;
      const u = useDb.getState().users.find((x) => x.id === p.userId);
      if (!u) return;
      runGuarded(() => {
        const href = demoTargetFor(window.location.pathname, p);
        pendingTarget = { role: p.role, href };
        loginDemo(u, { role: p.role })
          .then(() => {
            // bir xil rol (AKM ↔ AKM) — qobiq yo'naltirmaydi, o'zimiz o'tamiz
            if (p.role === role) {
              pendingTarget = null;
              router.push(href);
            }
            toast.success(`Endi: ${p.label}`, { id: 'demo-switch', description: u.fullName.split(' ').slice(0, 2).join(' '), duration: 2500 });
          })
          .catch((e: Error) => {
            pendingTarget = null;
            toast.error(e.message);
          });
      });
    },
    [role, router],
  );

  // Alt+1…4 — personaga o'tish (Mac'da Option+raqam belgi beradi — e.code bo'yicha)
  useEffect(() => {
    if (!DEMO_LOGIN_ENABLED) return;
    const onKey = (e: KeyboardEvent) => {
      if (!e.altKey || e.ctrlKey || e.metaKey || e.shiftKey || e.repeat) return;
      const m = /^Digit([1-4])$/.exec(e.code);
      if (!m) return;
      const p = DEMO_PERSONAS.find((x) => x.key === m[1]);
      if (!p) return;
      e.preventDefault();
      switchTo(p);
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [switchTo]);

  // tiklashdan keyingi qayta yuklanish — tasdiq xabari
  useEffect(() => {
    try {
      if (sessionStorage.getItem(RESET_FLAG)) {
        sessionStorage.removeItem(RESET_FLAG);
        toast.success("Demo ma'lumotlari tiklandi", { description: "Hisobotlar, hisobot yuborishlar va bildirishnomalar boshlang'ich holatda." });
      }
    } catch {
      // sessionStorage yo'q (maxfiy rejim) — xabarsiz
    }
  }, []);

  const doReset = () => {
    if (isServerMode()) {
      setBusy(true);
      resetServerDemo()
        .then(() => toast.success("Demo ma'lumotlari tiklandi"))
        .catch((e: Error) => toast.error(e.message))
        .finally(() => setBusy(false));
      return;
    }
    try {
      sessionStorage.setItem(RESET_FLAG, '1');
    } catch {
      // xabarsiz davom etamiz
    }
    setBusy(true);
    runGuarded(() => resetDemoData({ keepSession: true, to: ROLE_HOME[role] }));
  };

  if (!DEMO_LOGIN_ENABLED) return null;

  return (
    <>
      <Popover open={open} onOpenChange={setOpen}>
        <PopoverTrigger asChild>
          <button
            className={cn(
              'inline-flex h-10 shrink-0 items-center gap-2 rounded-full border border-dashed border-[color-mix(in_oklab,var(--color-primary-hex),transparent_55%)] bg-[var(--color-primary-soft)] pr-3.5 pl-3 text-[13px] max-xl:w-10 max-xl:justify-center max-xl:px-0 font-semibold whitespace-nowrap text-[var(--color-primary-hex)] transition hover:border-solid',
              'focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:outline-none',
            )}
            aria-label={`Demo boshqaruvi — joriy: ${current?.label ?? 'foydalanuvchi'}`}
            title="Taqdimot rejimi: persona almashtirish (Alt+1…4)"
          >
            <Presentation className="size-4" />
            <span className="max-xl:hidden">Demo</span>
            <span className="h-3.5 w-px bg-[color-mix(in_oklab,var(--color-primary-hex),transparent_65%)] max-xl:hidden" aria-hidden />
            <span className="max-w-32 truncate font-medium max-xl:hidden">{current?.short ?? 'Persona'}</span>
          </button>
        </PopoverTrigger>
        <PopoverContent align="end" sideOffset={8} className="w-[340px] gap-0 p-0">
          <div className="border-b px-4 pt-3.5 pb-3">
            <div className="flex items-center gap-2 text-[14px] font-semibold">
              <Presentation className="size-4 text-[var(--color-primary-hex)]" /> Taqdimot rejimi
            </div>
            <p className="mt-0.5 text-[12.5px] leading-snug text-muted-foreground">Bir bosishda boshqa rolga o&apos;ting — joriy hisobot o&apos;sha rolda ochiladi.</p>
          </div>
          <ul className="p-1.5" role="list">
            {DEMO_PERSONAS.map((p) => {
              const u = users.find((x) => x.id === p.userId);
              const active = current?.key === p.key;
              return (
                <li key={p.key}>
                  <button
                    onClick={() => switchTo(p)}
                    aria-current={active ? 'true' : undefined}
                    className={cn(
                      'flex w-full items-center gap-3 rounded-[10px] px-2.5 py-2 text-left transition-colors hover:bg-secondary focus-visible:bg-secondary focus-visible:outline-none',
                      active && 'bg-secondary',
                    )}
                  >
                    <span className={cn('flex size-9 shrink-0 items-center justify-center rounded-full text-[12px] font-semibold', ROLE_TONE[p.role])}>
                      {(u?.fullName ?? p.label)
                        .split(' ')
                        .slice(0, 2)
                        .map((x) => x[0])
                        .join('')}
                    </span>
                    <span className="min-w-0 flex-1">
                      <span className={cn('block truncate text-[13.5px]', active ? 'font-semibold' : 'font-medium')}>{p.label}</span>
                      <span className="block truncate text-[12px] text-muted-foreground">{p.sub}</span>
                    </span>
                    {active ? (
                      <Check className="size-4 shrink-0 text-[var(--color-primary-hex)]" />
                    ) : (
                      <kbd className="hidden h-5 shrink-0 items-center rounded-[5px] border bg-card px-1.5 font-sans text-[11px] font-medium text-muted-foreground sm:inline-flex">Alt {p.key}</kbd>
                    )}
                  </button>
                </li>
              );
            })}
          </ul>
          {canReset && (
            <div className="border-t p-1.5">
              <button
                onClick={() => {
                  setOpen(false);
                  setResetOpen(true);
                }}
                disabled={busy}
                className="flex w-full items-center gap-3 rounded-[10px] px-2.5 py-2 text-left text-[13.5px] font-medium transition-colors hover:bg-secondary focus-visible:bg-secondary focus-visible:outline-none disabled:opacity-50"
              >
                <span className="flex size-9 shrink-0 items-center justify-center rounded-full bg-secondary text-muted-foreground">
                  <RotateCcw className="size-4" />
                </span>
                <span className="min-w-0 flex-1">
                  <span className="block">Demo ma&apos;lumotni tiklash</span>
                  <span className="block text-[12px] font-normal text-muted-foreground">Boshlang&apos;ich holat, bugungi sana bo&apos;yicha</span>
                </span>
              </button>
            </div>
          )}
        </PopoverContent>
      </Popover>
      <ConfirmDialog
        open={resetOpen}
        onOpenChange={setResetOpen}
        title="Demo ma'lumotni tiklash"
        destructive
        confirmLabel="Tiklash"
        onConfirm={doReset}
        description={
          isServerMode() ? (
            <>
              Serverdagi <b>barcha foydalanuvchilar</b> kiritgan o&apos;zgarishlar o&apos;chiriladi va demo bugungi sanadan boshlab qayta quriladi. Boshqa
              foydalanuvchilar qayta kirishi kerak bo&apos;ladi.
            </>
          ) : (
            <>Shu brauzerda kiritilgan barcha o&apos;zgarishlar (hisobotlar, hisobot yuborishlar, shablonlar, bildirishnomalar) o&apos;chiriladi va demo bugungi sanadan boshlab qayta quriladi. Joriy persona saqlanadi.</>
          )
        }
      />
    </>
  );
}
