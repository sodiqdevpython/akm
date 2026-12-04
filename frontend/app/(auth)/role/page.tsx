'use client';

import { useEffect, useState } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { ArrowRight, BarChart3, Check, ChevronRight, CircleHelp, FileText, Library, LibraryBig, Lock, PencilRuler, UserRoundCog } from 'lucide-react';
import { toast } from 'sonner';
import type { Role } from '@/types';
import { cn } from '@/lib/utils';
import { useCurrentUser, useHydrated } from '@/services/hooks';
import { chooseRole, logout } from '@/services/auth';
import { destinationFor, readNextParam } from '@/components/shell/nextPath';
import { IconHalo, PageSkeleton } from '@/components/common/states';
import { Button } from '@/components/ui/button';

const INFO: Record<Role, { title: string; desc: string; icon: typeof Library; can: string[]; tile: string }> = {
  leader: {
    title: 'Rahbar',
    desc: "Respublika bo'yicha umumiy statistika, hududlar reytingi, hisobot intizomi va anomaliyalar",
    icon: BarChart3,
    can: ['Respublika paneli va xarita', 'Hududlar va AKMlar reytingi', 'Tahliliy hisobotlarni yuklab olish'],
    tile: 'bg-[var(--tone-blue-bg)] text-[var(--tone-blue-fg)]',
  },
  manager: {
    title: 'Boshqaruvchi',
    desc: "Shakllar konstruktori, hisobot yuborishlar, hisobotlarni qabul qilish va qaytarish, tashkilotlar reestri",
    icon: PencilRuler,
    can: ["Hisobot yuborish va muddatlarni boshqarish", 'Hisobotlarni tekshirish va qabul qilish', 'Shakllar va tashkilotlar reestri'],
    tile: 'bg-[var(--tone-violet-bg)] text-[var(--tone-violet-fg)]',
  },
  akm: {
    title: 'AKM',
    desc: "Hisobotlarni to'ldirish va yuborish, ball va profil",
    icon: Library,
    can: ["Hisobot shakllarini to'ldirish va yuborish", "Ball va o'rinni kuzatish", 'Kutubxona profilini yuritish'],
    tile: 'bg-[var(--tone-green-bg)] text-[var(--tone-green-fg)]',
  },
};

export default function RolePage() {
  const hydrated = useHydrated();
  const user = useCurrentUser();
  const router = useRouter();
  const [picked, setPicked] = useState<Role | null>(null);

  useEffect(() => {
    if (!hydrated) return;
    const next = readNextParam();
    if (!user) router.replace(next ? `/login?next=${encodeURIComponent(next)}` : '/login');
    else if (user.roles.length === 1) {
      const only = user.roles[0];
      void chooseRole(only)
        .then(() => router.replace(destinationFor(only, next)))
        .catch((e: Error) => toast.error(e.message));
    }
  }, [hydrated, user, router]);

  if (!hydrated || !user)
    return (
      <div className="p-6">
        <PageSkeleton />
      </div>
    );

  const selected = picked ?? user.roles[0];
  const go = async (r: Role) => {
    try {
      await chooseRole(r);
      router.push(destinationFor(r, readNextParam()));
    } catch (e) {
      toast.error((e as Error).message);
    }
  };

  return (
    <div className="dot-grid flex min-h-dvh flex-col bg-[var(--color-subtle)] px-4 py-6 sm:px-8 sm:py-8">
      <div className="flex items-center gap-3">
        <div className="flex items-center gap-2.5">
          <span className="brand-grad flex size-9 shrink-0 items-center justify-center rounded-full shadow-[0_2px_6px_-1px_rgb(37_99_235/0.45)]">
            <LibraryBig className="size-[18px]" strokeWidth={2.2} />
          </span>
          <span className="text-[18px] font-semibold tracking-[-0.02em]">AKM Monitoring</span>
        </div>
      </div>

      <div className="flex flex-1 items-center justify-center py-10">
        <div className="fade-in-up w-full max-w-[520px] rounded-2xl border bg-card p-6 shadow-[var(--shadow-pop)] sm:p-8">
          <div className="flex flex-col items-center text-center">
            <IconHalo size="lg">
              <UserRoundCog />
            </IconHalo>
            <h1 className="mt-5 text-[24px] leading-tight font-semibold tracking-[-0.02em]">Rolni tanlang</h1>
            <p className="mt-2 text-[15px] text-muted-foreground">
              <span className="font-medium text-foreground">{user.fullName}</span>, sizda bir nechta rol mavjud. Keyinroq yuqori paneldan almashtirish mumkin.
            </p>
          </div>

          <div role="radiogroup" aria-label="Rollar" className="mt-7 space-y-3">
            {user.roles.map((r) => {
              const I = INFO[r];
              const active = r === selected;
              return (
                <button
                  key={r}
                  type="button"
                  role="radio"
                  aria-checked={active}
                  onClick={() => setPicked(r)}
                  onDoubleClick={() => go(r)}
                  className={cn(
                    'flex w-full min-w-0 items-start gap-3.5 rounded-[14px] border bg-card p-4 text-left transition focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:outline-none',
                    active ? 'border-[var(--brand)] bg-[var(--color-primary-soft)]/40 ring-3 ring-[var(--brand)]/10' : 'border-input hover:border-foreground/20 hover:bg-[var(--color-subtle)]',
                  )}
                >
                  <span className={cn('flex size-11 shrink-0 items-center justify-center rounded-[12px]', I.tile)}>
                    <I.icon className="size-5" />
                  </span>
                  <span className="min-w-0 flex-1">
                    <span className="block text-[15px] font-semibold">{I.title}</span>
                    <span className="mt-0.5 block text-[13px] leading-snug text-muted-foreground">{I.desc}</span>
                    {active && (
                      <span className="mt-3 block space-y-1.5 border-t pt-3">
                        {I.can.map((c) => (
                          <span key={c} className="flex items-start gap-2 text-[13px]">
                            <Check className="mt-0.5 size-3.5 shrink-0 text-[var(--tone-green-fg)]" />
                            {c}
                          </span>
                        ))}
                      </span>
                    )}
                  </span>
                  {active ? (
                    <span className="mt-0.5 flex size-5 shrink-0 items-center justify-center rounded-full bg-primary text-white">
                      <Check className="size-3" strokeWidth={3} />
                    </span>
                  ) : (
                    <ChevronRight className="mt-0.5 size-5 shrink-0 text-[var(--color-text-faint)]" />
                  )}
                </button>
              );
            })}
          </div>

          <Button className="mt-6 h-12 w-full rounded-[12px] text-[15px]" onClick={() => void go(selected)}>
            {INFO[selected].title} sifatida davom etish <ArrowRight />
          </Button>
          <p className="mt-4 text-center text-[13px] text-muted-foreground">
            Bu siz emasmisiz?{' '}
            <Link href="/login" onClick={() => void logout()} className="font-medium text-[var(--color-primary-hex)] hover:underline">
              Boshqa hisob bilan kirish
            </Link>
          </p>
        </div>
      </div>

      <footer className="flex flex-col-reverse gap-3 text-[13px] text-muted-foreground sm:flex-row sm:items-center sm:justify-between">
        <span className="whitespace-nowrap">© 2026 AKM Monitoring</span>
        <nav className="flex flex-wrap items-center gap-x-5 gap-y-2">
          {[
            { icon: Lock, label: 'Maxfiylik', msg: "Shaxsiy ma'lumotlar O'zbekiston Respublikasi qonunchiligiga muvofiq himoyalanadi." },
            { icon: FileText, label: 'Shartlar', msg: 'Tizimdan faqat xizmat maqsadlarida, vakolatli xodimlar foydalanadi.' },
            { icon: CircleHelp, label: 'Yordam', msg: "Rollar bo'yicha savollar uchun Milliy kutubxona axborot tizimlari bo'limiga murojaat qiling." },
          ].map((l) => (
            <button key={l.label} type="button" onClick={() => toast.info(l.msg)} className="inline-flex items-center gap-1.5 transition hover:text-foreground">
              <l.icon className="size-3.5" /> {l.label}
            </button>
          ))}
        </nav>
      </footer>
    </div>
  );
}
