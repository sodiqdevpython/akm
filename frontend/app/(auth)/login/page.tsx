'use client';

import { useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from '@/lib/zod';
import { toast } from 'sonner';
import {
  ArrowLeft,
  BarChart3,
  Bell,
  Building2,
  CircleAlert,
  CircleHelp,
  Eye,
  EyeOff,
  FileText,
  KeyRound,
  LayoutDashboard,
  LibraryBig,
  Loader2,
  Lock,
  LogIn,
  Megaphone,
  MessageSquareText,
  Search,
  Settings,
  ShieldCheck,
  UserRound,
} from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Checkbox } from '@/components/ui/checkbox';
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { useDb } from '@/services/store';
import { useSession } from '@/services/session';
import { DEMO_LOGIN_ENABLED, loginDemo, loginWithPassword } from '@/services/auth';
import { DRF_ENABLED } from '@/services/drf';
import { useHydrated } from '@/services/hooks';
import { OrgAvatar } from '@/components/common/visual';
import { IconHalo } from '@/components/common/states';
import { TONE } from '@/components/common/badges';
import { cn } from '@/lib/utils';
import { destinationFor, readNextParam } from '@/components/shell/nextPath';
import type { Role, User } from '@/types';

const schema = z.object({
  login: z.string().min(2, 'Loginni kiriting'),
  password: z.string().min(4, "Parol kamida 4 belgi bo'lishi kerak"),
});
type Form = z.infer<typeof schema>;

const DEMO_CODE = '123456';
const RESEND_SECONDS = 60;

const ROLE_CHIP: Record<Role, { label: string; cls: string }> = {
  akm: { label: 'AKM', cls: TONE.green },
  manager: { label: 'Boshqaruvchi', cls: TONE.violet },
  leader: { label: 'Rahbar', cls: TONE.blue },
};

const SLIDES = [
  { title: 'Hududiy AKMlar monitoringi bitta panelda', desc: "Hisobotlar, tekshiruv natijalari va hududlar reytingi — barchasi bir joyda, kuzatish uchun qulay ko'rinishda." },
  { title: 'Hisobotlar avtomatik tekshiriladi', desc: "J1–J10 shakllari onlayn to'ldiriladi, xatolar darhol ko'rsatiladi va sifat ballga aylanadi." },
  { title: 'Respublika tahlili bir qarashda', desc: "Hududlar reytingi, dinamika va anomaliyalar — qaror qabul qilish uchun tayyor ko'rsatkichlar." },
];

function BrandMark() {
  return (
    <header className="flex items-center gap-2.5">
      <span className="brand-grad flex size-9 shrink-0 items-center justify-center rounded-full shadow-[0_2px_6px_-1px_rgb(37_99_235/0.45)]">
        <LibraryBig className="size-[18px]" strokeWidth={2.2} />
      </span>
      <span className="text-[18px] font-semibold tracking-[-0.02em]">AKM Monitoring</span>
    </header>
  );
}

function AuthFooter() {
  const links = [
    { icon: Lock, label: 'Maxfiylik', msg: "Shaxsiy ma'lumotlar O'zbekiston Respublikasi qonunchiligiga muvofiq himoyalanadi." },
    { icon: FileText, label: 'Shartlar', msg: 'Tizimdan faqat xizmat maqsadlarida, vakolatli xodimlar foydalanadi.' },
    { icon: CircleHelp, label: 'Yordam', msg: "Kirishda muammo bo'lsa, Milliy kutubxona axborot tizimlari bo'limiga murojaat qiling." },
  ];
  return (
    <footer className="flex flex-col-reverse gap-3 text-[13px] text-muted-foreground sm:flex-row sm:items-center sm:justify-between">
      <span className="whitespace-nowrap">© 2026 AKM Monitoring</span>
      <nav className="flex flex-wrap items-center gap-x-5 gap-y-2">
        {links.map((l) => (
          <button key={l.label} type="button" onClick={() => toast.info(l.msg)} className="inline-flex items-center gap-1.5 transition hover:text-foreground">
            <l.icon className="size-3.5" /> {l.label}
          </button>
        ))}
      </nav>
    </footer>
  );
}

function FieldError({ message }: { message?: string }) {
  if (!message) return null;
  return (
    <p className="flex items-center gap-1.5 text-[13px] text-destructive">
      <CircleAlert className="size-3.5 shrink-0" /> {message}
    </p>
  );
}

/** O'ng panel: qiyshaytirilgan AKM paneli maketi (faqat bezak) */
function DashboardPreview() {
  const nav = [
    { icon: LayoutDashboard, label: 'Boshqaruv paneli', active: true },
    { icon: FileText, label: 'Hisobotlar' },
    { icon: Megaphone, label: "Hisobot yuborishlar" },
    { icon: Building2, label: 'Tashkilotlar' },
    { icon: BarChart3, label: 'Tahlil' },
    { icon: MessageSquareText, label: 'Murojaatlar' },
    { icon: Settings, label: 'Sozlamalar' },
  ];
  const kpis = [
    { label: 'Hisobotlar', value: '1 248', delta: '12%' },
    { label: "O'rtacha ball", value: '84,6', delta: '3,1%' },
    { label: 'Muddatida', value: '92%', delta: '4%' },
  ];
  const months = ['Yan', 'Fev', 'Mar', 'Apr', 'May', 'Iyun', 'Iyul'];
  const heat = [0, 2, 1, 3, 0, 1, 2, 1, 3, 0, 2, 1, 0, 3, 2, 1, 0, 2, 3, 1, 0, 1, 2, 0];
  return (
    <div
      aria-hidden
      className="pointer-events-none absolute top-[12%] left-[16%] w-[900px] origin-top-left select-none [transform:perspective(2200px)_rotateX(12deg)_rotateY(-20deg)_rotateZ(7deg)]"
    >
      <div className="rounded-[30px] bg-[#16161d] p-3 shadow-[0_40px_80px_-20px_rgb(60_0_20/0.55),0_0_0_1px_rgb(255_255_255/0.08)]">
        <div className="grid h-[580px] grid-cols-[176px_minmax(0,1fr)] overflow-hidden rounded-[20px] bg-card text-foreground">
          {/* mini sidebar */}
          <div className="flex flex-col border-r p-3">
            <div className="flex items-center gap-1.5 px-1">
              <span className="brand-grad flex size-6 items-center justify-center rounded-full">
                <LibraryBig className="size-3" />
              </span>
              <span className="text-[11px] font-semibold">AKM Monitoring</span>
            </div>
            <div className="mt-3 flex h-7 items-center gap-1.5 rounded-[7px] border px-2 text-[9px] text-muted-foreground">
              <Search className="size-2.5" /> Qidirish
              <span className="ml-auto rounded border px-1 text-[8px]">⌘K</span>
            </div>
            <div className="mt-3 px-1 text-[8px] font-medium tracking-wide text-[var(--color-text-faint)] uppercase">Asosiy menyu</div>
            <div className="mt-1.5 space-y-0.5">
              {nav.map((n) => (
                <div
                  key={n.label}
                  className={cn(
                    'flex h-7 items-center gap-1.5 rounded-[7px] px-2 text-[10px]',
                    n.active ? 'bg-[var(--color-primary-soft)] font-semibold text-[var(--color-primary-hex)]' : 'text-muted-foreground',
                  )}
                >
                  <n.icon className="size-3" /> {n.label}
                </div>
              ))}
            </div>
            <div className="brand-grad mt-auto rounded-[10px] p-2.5">
              <div className="text-[10px] font-semibold">Yangi hisobot yuborish</div>
              <div className="mt-0.5 text-[8px] leading-snug text-white/80">Hisobotni bir necha qadamda AKMlarga yuboring</div>
              <div className="mt-2 h-5 rounded-[6px] bg-white/95" />
            </div>
          </div>

          {/* asosiy qism */}
          <div className="min-w-0 space-y-3 bg-[var(--color-subtle)] p-4">
            <div className="flex items-center justify-between">
              <div className="text-[13px] font-semibold">Boshqaruv paneli</div>
              <div className="flex items-center gap-1.5">
                <span className="flex h-6 items-center gap-1 rounded-full border bg-card px-2 text-[8.5px] text-muted-foreground">Oxirgi yangilanish: bugun</span>
                <span className="flex size-6 items-center justify-center rounded-full border bg-card text-muted-foreground">
                  <Bell className="size-3" />
                </span>
              </div>
            </div>

            <div className="grid grid-cols-3 gap-2.5">
              {kpis.map((k) => (
                <div key={k.label} className="rounded-[12px] border bg-secondary p-1">
                  <div className="rounded-[9px] border bg-card px-2.5 py-2">
                    <div className="text-[7.5px] font-medium tracking-wide text-[var(--color-text-faint)] uppercase">{k.label}</div>
                    <div className="mt-0.5 text-[16px] font-semibold tracking-[-0.02em]">{k.value}</div>
                  </div>
                  <div className="flex items-center gap-1 px-1.5 pt-1 pb-0.5 text-[7.5px] text-muted-foreground">
                    <span className="rounded-full bg-[var(--tone-green-bg)] px-1 font-semibold text-[var(--tone-green-fg)]">↑ {k.delta}</span>
                    o&apos;tgan oyga nisbatan
                  </div>
                </div>
              ))}
            </div>

            <div className="rounded-[12px] border bg-card">
              <div className="flex items-center justify-between border-b px-3 py-2">
                <span className="text-[10.5px] font-semibold">Hisobot topshirish dinamikasi</span>
                <span className="rounded-[6px] border px-1.5 py-0.5 text-[8px] text-muted-foreground">Oylik</span>
              </div>
              <div className="px-3 pt-2 pb-2">
                <div className="flex items-center gap-1.5">
                  <span className="text-[15px] font-semibold tracking-[-0.02em]">1 248</span>
                  <span className="rounded-full bg-[var(--tone-green-bg)] px-1 text-[7.5px] font-semibold text-[var(--tone-green-fg)]">↑ 12%</span>
                  <span className="ml-auto flex items-center gap-2 text-[7.5px] text-muted-foreground">
                    <span className="flex items-center gap-1"><span className="size-1.5 rounded-[2px] bg-[var(--series-1)]" />Viloyat</span>
                    <span className="flex items-center gap-1"><span className="size-1.5 rounded-[2px] bg-[var(--series-2)]" />Tuman</span>
                    <span className="flex items-center gap-1"><span className="size-1.5 rounded-[2px] bg-[var(--series-3)]" />Maktab</span>
                  </span>
                </div>
                <svg viewBox="0 0 600 150" className="mt-1 h-[140px] w-full overflow-visible">
                  <defs>
                    <linearGradient id="akm-login-area" x1="0" x2="0" y1="0" y2="1">
                      <stop offset="0%" style={{ stopColor: 'var(--series-1)', stopOpacity: 0.16 }} />
                      <stop offset="100%" style={{ stopColor: 'var(--series-1)', stopOpacity: 0 }} />
                    </linearGradient>
                  </defs>
                  {[20, 55, 90, 125].map((y) => (
                    <line key={y} x1="0" x2="600" y1={y} y2={y} strokeDasharray="4 4" className="stroke-[var(--chart-grid)]" strokeWidth="1" />
                  ))}
                  <rect x="438" y="8" width="44" height="130" rx="8" className="fill-[var(--series-2)]" fillOpacity="0.08" />
                  <path d="M0,95 C40,70 70,40 110,55 S180,120 220,90 S300,30 340,45 S420,110 460,80 S540,35 600,50 L600,150 L0,150 Z" fill="url(#akm-login-area)" />
                  <path d="M0,95 C40,70 70,40 110,55 S180,120 220,90 S300,30 340,45 S420,110 460,80 S540,35 600,50" fill="none" strokeWidth="2.2" className="stroke-[var(--series-1)]" />
                  <path d="M0,110 C40,100 70,60 110,70 S180,40 220,60 S300,100 340,85 S420,50 460,60 S540,90 600,70" fill="none" strokeWidth="2.2" className="stroke-[var(--series-2)]" />
                  <path d="M0,122 C40,116 80,100 110,106 S180,86 220,96 S300,122 340,112 S420,96 460,102 S540,112 600,98" fill="none" strokeWidth="2.2" className="stroke-[var(--series-3)]" />
                  {[80, 60, 102].map((y, i) => (
                    <circle key={i} cx="460" cy={y} r="4" strokeWidth="2" className={cn('fill-card', i === 0 ? 'stroke-[var(--series-1)]' : i === 1 ? 'stroke-[var(--series-2)]' : 'stroke-[var(--series-3)]')} />
                  ))}
                </svg>
                <div className="mt-1 flex justify-between px-1 text-[7.5px] text-[var(--color-text-faint)]">
                  {months.map((m) => (
                    <span key={m} className={cn(m === 'Iyun' && 'font-semibold text-foreground')}>
                      {m}
                    </span>
                  ))}
                </div>
              </div>
            </div>

            <div className="grid grid-cols-2 gap-2.5">
              <div className="rounded-[12px] border bg-card p-3">
                <div className="text-[10px] font-semibold">Hududlar bo&apos;yicha topshirish</div>
                <div className="mt-2 space-y-2">
                  {[
                    { l: 'Namangan', v: 94, cls: 'bg-[var(--series-3)]' },
                    { l: 'Toshkent sh.', v: 81, cls: 'bg-[var(--series-1)]' },
                    { l: "Farg'ona", v: 67, cls: 'bg-[var(--series-2)]' },
                  ].map((b) => (
                    <div key={b.l}>
                      <div className="flex justify-between text-[8px] text-muted-foreground">
                        <span>{b.l}</span>
                        <span>{b.v}%</span>
                      </div>
                      <div className="mt-1 h-1.5 rounded-full bg-[var(--chart-grid)]">
                        <div className={cn('h-full rounded-full', b.cls)} style={{ width: `${b.v}%` }} />
                      </div>
                    </div>
                  ))}
                </div>
              </div>
              <div className="rounded-[12px] border bg-card p-3">
                <div className="text-[10px] font-semibold">Faollik xaritasi</div>
                <div className="mt-2 grid grid-cols-8 gap-1">
                  {heat.map((v, i) => (
                    <span
                      key={i}
                      className={cn(
                        'h-3.5 rounded-[3px]',
                        v === 0 ? 'bg-[var(--chart-grid)]' : v === 1 ? 'bg-[var(--series-2)]/25' : v === 2 ? 'bg-[var(--series-2)]/55' : 'bg-[var(--series-2)]',
                      )}
                    />
                  ))}
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

function ShowcasePanel() {
  const [slide, setSlide] = useState(0);
  // sichqoncha ustida yoki fokus ichida bo'lsa — to'xtaydi; "harakatni kamaytirish" yoqilgan bo'lsa — umuman aylanmaydi
  const [hovered, setHovered] = useState(false);
  const [focused, setFocused] = useState(false);
  const [reduced, setReduced] = useState(false);
  useEffect(() => {
    const mq = window.matchMedia('(prefers-reduced-motion: reduce)');
    const sync = () => setReduced(mq.matches);
    sync();
    mq.addEventListener('change', sync);
    return () => mq.removeEventListener('change', sync);
  }, []);
  const paused = hovered || focused || reduced;
  useEffect(() => {
    if (paused) return;
    const t = setInterval(() => setSlide((s) => (s + 1) % SLIDES.length), 6000);
    return () => clearInterval(t);
  }, [slide, paused]);
  const s = SLIDES[slide];
  return (
    <aside
      aria-label="Tizim imkoniyatlari"
      data-auth-showcase
      className="sticky top-0 hidden h-dvh self-start p-4 lg:block xl:p-6"
      onMouseEnter={() => setHovered(true)}
      onMouseLeave={() => setHovered(false)}
      onFocus={() => setFocused(true)}
      onBlur={(e) => {
        if (!e.currentTarget.contains(e.relatedTarget as Node | null)) setFocused(false);
      }}
    >
      <div className="brand-grad relative flex h-full flex-col overflow-hidden rounded-[24px]">
        {/* yulduzli tekstura */}
        <span aria-hidden className="pointer-events-none absolute inset-0 bg-[radial-gradient(circle_at_1px_1px,rgb(255_255_255/0.32)_1px,transparent_0)] [background-size:34px_34px] [mask-image:linear-gradient(180deg,#000,transparent_85%)]" />
        <span aria-hidden className="pointer-events-none absolute inset-0 bg-[radial-gradient(circle_at_1px_1px,rgb(255_255_255/0.2)_1px,transparent_0)] [background-position:17px_11px] [background-size:57px_47px]" />
        {/* yorug'lik nuri */}
        <span aria-hidden className="pointer-events-none absolute inset-0 bg-[linear-gradient(112deg,rgb(255_255_255/0.16)_0%,rgb(255_255_255/0.05)_28%,transparent_42%)]" />
        <span aria-hidden className="pointer-events-none absolute -top-40 -right-32 size-[520px] rounded-full bg-[radial-gradient(closest-side,rgb(255_255_255/0.18),transparent)]" />

        {/* maket — o'z maydonida, pastga qarab so'nadi: sarlavha har qanday balandlikda toza ko'k fonda turadi */}
        <div className="relative min-h-0 flex-1 [mask-image:linear-gradient(180deg,#000_68%,transparent_99%)]">
          <DashboardPreview />
        </div>

        {/* pastki matn (balandligi qat'iy — slaydlar almashganda maket sakramaydi) */}
        <div className="relative z-10 flex h-[208px] shrink-0 flex-col items-center justify-end px-8 pb-10 text-center text-white xl:h-[216px]">
          <h2 key={slide} className="fade-in-up mx-auto max-w-[520px] text-[26px] leading-[1.15] font-semibold tracking-[-0.02em] text-balance xl:text-[28px]">
            {s.title}
          </h2>
          <p key={`d${slide}`} className="fade-in-up mx-auto mt-3 max-w-[460px] text-[15px] leading-relaxed text-pretty text-white/85">{s.desc}</p>
          <div className="mt-6 flex items-center justify-center gap-2">
            {SLIDES.map((x, i) => (
              <button
                key={x.title}
                type="button"
                aria-label={`${i + 1}-slayd`}
                aria-current={i === slide}
                onClick={() => setSlide(i)}
                className={cn('h-2 rounded-full transition-all duration-300 focus-visible:ring-2 focus-visible:ring-white/70 focus-visible:outline-none', i === slide ? 'w-8 bg-white' : 'w-2 bg-white/45 hover:bg-white/70')}
              />
            ))}
          </div>
        </div>
      </div>
    </aside>
  );
}

export default function LoginPage() {
  const router = useRouter();
  const hydrated = useHydrated();
  const users = useDb((s) => s.users);
  const session = useSession();
  const [pending, setPending] = useState<User | null>(null);
  // 2FA bosqichida server kirishi uchun (faqat xotirada, saqlanmaydi)
  const [password, setPassword] = useState('');
  const [code, setCode] = useState('');
  const [codeError, setCodeError] = useState(false);
  const [busy, setBusy] = useState(false);
  const [showPassword, setShowPassword] = useState(false);
  const [remember, setRemember] = useState(true);
  const [seconds, setSeconds] = useState(RESEND_SECONDS);
  const [provider, setProvider] = useState<null | 'oneid' | 'eimzo'>(null);
  const { register, handleSubmit, formState, setError, setValue, clearErrors } = useForm<Form>({ resolver: zodResolver(schema), defaultValues: { login: '', password: '' } });

  useEffect(() => {
    if (hydrated && session.userId && session.role) router.replace(destinationFor(session.role, readNextParam()));
  }, [hydrated, session.userId, session.role, router]);

  // SMS kodni qayta yuborish taymeri
  useEffect(() => {
    if (!pending || seconds <= 0) return;
    const t = setTimeout(() => setSeconds((s) => s - 1), 1000);
    return () => clearTimeout(t);
  }, [pending, seconds]);

  const go = (role: Role | null) => {
    const next = readNextParam();
    if (role) router.push(destinationFor(role, next));
    else router.push(next ? `/role?next=${encodeURIComponent(next)}` : '/role');
  };

  // OneID / E-IMZO (demo): foydalanuvchi tanlanadi — server rejimida sessiya serverda ochiladi
  const finishDemo = async (u: User, via: 'oneid' | 'eimzo') => {
    setBusy(true);
    try {
      go(await loginDemo(u, { provider: via }));
    } catch (e) {
      toast.error((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const sendCode = () => {
    setSeconds(RESEND_SECONDS);
    toast.info(`SMS kod yuborildi (demo): ${DEMO_CODE}`, { id: 'sms-code', duration: 8000 });
  };

  const onSubmit = async (f: Form) => {
    setBusy(true);
    await new Promise((r) => setTimeout(r, 400));
    setBusy(false);
    if (DRF_ENABLED) {
      // haqiqiy backend: foydalanuvchilar ro'yxati brauzerda yo'q, SMS bosqichi ham — to'g'ridan-to'g'ri login + parol
      setBusy(true);
      try {
        go(await loginWithPassword({ id: '', login: f.login.trim(), roles: [] }, f.password, ''));
      } catch (e) {
        toast.error((e as Error).message);
      } finally {
        setBusy(false);
      }
      return;
    }
    const u = users.find((x) => x.login.toLowerCase() === f.login.trim().toLowerCase());
    if (!u) {
      setError('login', { message: 'Bunday foydalanuvchi topilmadi' });
      return;
    }
    setCode('');
    setCodeError(false);
    setPassword(f.password);
    setPending(u);
    sendCode();
  };

  const verify = async () => {
    setBusy(true);
    await new Promise((r) => setTimeout(r, 350));
    setBusy(false);
    if (code !== DEMO_CODE) {
      setCodeError(true);
      toast.error("Kod noto'g'ri");
      return;
    }
    setBusy(true);
    try {
      const role = await loginWithPassword(pending!, password, code);
      setPassword('');
      // SMS kod xabari panelga o'tib ketmasin
      toast.dismiss('sms-code');
      go(role);
    } catch (e) {
      const err = e as Error & { code?: string };
      if (err.code === 'bad_code') setCodeError(true);
      toast.error(err.message);
    } finally {
      setBusy(false);
    }
  };

  if (!hydrated) return <div className="min-h-screen bg-background" />;

  const loginErr = formState.errors.login?.message;
  const passErr = formState.errors.password?.message;

  return (
    <div className="grid min-h-dvh bg-background lg:grid-cols-2">
      {/* chap: forma */}
      <div className="flex min-h-dvh min-w-0 flex-col px-5 py-6 sm:px-8 sm:py-8">
        <BrandMark />

        <main className="flex flex-1 items-center justify-center py-8">
          <div className="w-full max-w-[440px]">
            {!pending ? (
              <div className="fade-in-up">
                <div className="flex flex-col items-center text-center">
                  <IconHalo size="lg">
                    <UserRound />
                  </IconHalo>
                  <h1 className="mt-5 text-[26px] leading-tight font-semibold tracking-[-0.02em]">Xush kelibsiz</h1>
                  <p className="mt-2 text-[15px] text-muted-foreground">Hisobingizga kiring — AKM xodimi, boshqaruvchi va rahbar uchun bitta hisob.</p>
                </div>

                <form onSubmit={handleSubmit(onSubmit)} className="mt-7 space-y-4" noValidate>
                  <div className="space-y-2">
                    <Label htmlFor="login" className="text-[13px] font-medium text-muted-foreground">
                      Login
                    </Label>
                    <div className="relative">
                      <UserRound className={cn('pointer-events-none absolute top-1/2 left-4 size-[18px] -translate-y-1/2', loginErr ? 'text-destructive' : 'text-[var(--color-text-faint)]')} />
                      <Input
                        id="login"
                        autoComplete="username"
                        placeholder="Loginingizni kiriting"
                        className="h-12 rounded-[12px] pl-11 text-[15px] md:text-[15px]"
                        {...register('login')}
                        aria-invalid={Boolean(loginErr)}
                        aria-describedby={loginErr ? 'login-error' : undefined}
                      />
                    </div>
                    <div id="login-error">
                      <FieldError message={loginErr} />
                    </div>
                  </div>

                  <div className="space-y-2">
                    <Label htmlFor="password" className="text-[13px] font-medium text-muted-foreground">
                      Parol
                    </Label>
                    <div className="relative">
                      <Lock className={cn('pointer-events-none absolute top-1/2 left-4 size-[18px] -translate-y-1/2', passErr ? 'text-destructive' : 'text-[var(--color-text-faint)]')} />
                      <Input
                        id="password"
                        type={showPassword ? 'text' : 'password'}
                        autoComplete="current-password"
                        placeholder="Parolingizni kiriting"
                        className="h-12 rounded-[12px] pr-12 pl-11 text-[15px] md:text-[15px]"
                        {...register('password')}
                        aria-invalid={Boolean(passErr)}
                        aria-describedby={passErr ? 'password-error' : undefined}
                      />
                      <button
                        type="button"
                        onClick={() => setShowPassword((v) => !v)}
                        aria-label={showPassword ? 'Parolni yashirish' : "Parolni ko'rsatish"}
                        className="absolute top-1/2 right-2 flex size-8 -translate-y-1/2 items-center justify-center rounded-[8px] text-[var(--color-text-faint)] transition hover:bg-muted hover:text-foreground"
                      >
                        {showPassword ? <EyeOff className="size-[18px]" /> : <Eye className="size-[18px]" />}
                      </button>
                    </div>
                    <div id="password-error">
                      <FieldError message={passErr} />
                    </div>
                  </div>

                  <div className="flex items-center justify-between gap-3">
                    <label className="flex cursor-pointer items-center gap-2 text-[14px] text-muted-foreground">
                      <Checkbox checked={remember} onCheckedChange={(v) => setRemember(v === true)} />
                      Meni eslab qol
                    </label>
                    <button
                      type="button"
                      onClick={() => toast.info("Parolni tiklash uchun tizim administratoriga murojaat qiling. Demo rejimda istalgan parol qabul qilinadi.")}
                      className="text-[14px] font-medium text-[var(--color-primary-hex)] hover:underline"
                    >
                      Parolni unutdingizmi?
                    </button>
                  </div>

                  <Button type="submit" className="h-12 w-full rounded-[12px] text-[15px]" disabled={busy}>
                    {busy ? <Loader2 className="animate-spin" /> : <LogIn />} Kirish
                  </Button>
                </form>

                {DEMO_LOGIN_ENABLED && (
                  <>
                    <div className="my-6 flex items-center gap-3 text-[12px] text-[var(--color-text-faint)]">
                      <div className="h-px flex-1 bg-border" /> yoki <div className="h-px flex-1 bg-border" />
                    </div>
                    <div className="grid grid-cols-2 gap-3">
                      <Button variant="outline" className="h-11 rounded-[12px]" onClick={() => setProvider('oneid')}>
                        <ShieldCheck className="text-[var(--tone-sky-fg)]" /> OneID
                      </Button>
                      <Button variant="outline" className="h-11 rounded-[12px]" onClick={() => setProvider('eimzo')}>
                        <KeyRound className="text-[var(--tone-green-fg)]" /> E-IMZO
                      </Button>
                    </div>
                  </>
                )}

                {/* demo foydalanuvchilar */}
                <div className="mt-6 rounded-2xl border bg-secondary p-1">
                  <div className="flex items-center justify-between px-3 pt-2 pb-2">
                    <span className="mono-label">Demo foydalanuvchilar</span>
                    <span className="text-[12px] text-[var(--color-text-faint)]">parol — istalgan</span>
                  </div>
                  <div className="divide-y overflow-hidden rounded-[12px] border bg-card">
                    {users.map((u) => (
                      <button
                        key={u.id}
                        type="button"
                        className="flex w-full items-center gap-3 px-3 py-2.5 text-left transition hover:bg-[var(--color-subtle)] focus-visible:bg-[var(--color-subtle)] focus-visible:outline-none"
                        onClick={() => {
                          setValue('login', u.login);
                          setValue('password', 'demo');
                          clearErrors();
                        }}
                      >
                        <OrgAvatar name={u.fullName} size="sm" />
                        <span className="min-w-0 flex-1">
                          <span className="block truncate text-[13.5px] font-medium">{u.fullName.split(' ').slice(0, 2).join(' ')}</span>
                          <span className="block truncate text-[12px] text-muted-foreground">{u.login}</span>
                        </span>
                        <span className="flex shrink-0 flex-wrap justify-end gap-1">
                          {u.roles.map((r) => (
                            <span key={r} className={cn('inline-flex h-[22px] items-center rounded-full px-2 text-[11.5px] font-medium', ROLE_CHIP[r].cls)}>
                              {ROLE_CHIP[r].label}
                            </span>
                          ))}
                        </span>
                      </button>
                    ))}
                  </div>
                </div>
                <p className="mt-4 text-center text-[12.5px] text-[var(--color-text-faint)]">OneID va E-IMZO · ikki bosqichli SMS tasdiqlash · sessiya 30 daqiqada yopiladi</p>
              </div>
            ) : (
              <div className="fade-in-up">
                <div className="flex flex-col items-center text-center">
                  <IconHalo size="lg">
                    <MessageSquareText />
                  </IconHalo>
                  <h1 className="mt-5 text-[26px] leading-tight font-semibold tracking-[-0.02em]">Ikki bosqichli tasdiqlash</h1>
                  <p className="mt-2 text-[15px] text-muted-foreground">
                    6 xonali tasdiqlash kodi quyidagi raqamga yuborildi
                    <span className="mt-0.5 block font-medium text-foreground">{pending.phone ?? '+998 ** *** ** **'}</span>
                  </p>
                  <span className="mt-3 inline-flex h-[24px] items-center gap-1.5 rounded-full bg-[var(--color-primary-soft)] px-2.5 text-[12.5px] font-medium text-[var(--color-primary-hex)]">
                    Demo kod: <span className="font-semibold tabular">{DEMO_CODE}</span>
                  </span>
                </div>

                {/* 6 ta katak: ko'rinadigan qutilar + shaffof input */}
                <label className="relative mt-8 grid grid-cols-6 gap-2 sm:gap-3">
                  {Array.from({ length: 6 }).map((_, i) => (
                    <span
                      key={i}
                      className={cn(
                        'flex h-14 items-center justify-center rounded-[12px] border bg-card text-[22px] font-semibold tabular shadow-[var(--shadow-xs)] transition',
                        codeError
                          ? 'border-destructive text-destructive'
                          : i === code.length
                            ? 'border-[var(--brand)] ring-3 ring-[var(--brand)]/15'
                            : i < code.length
                              ? 'border-foreground/30'
                              : 'border-input',
                      )}
                    >
                      {code[i] ?? (i === code.length && !codeError ? <span className="h-6 w-px animate-pulse bg-[var(--brand)]" /> : '')}
                    </span>
                  ))}
                  <input
                    aria-label="SMS kod"
                    aria-invalid={codeError}
                    inputMode="numeric"
                    autoComplete="one-time-code"
                    maxLength={6}
                    value={code}
                    onChange={(e) => {
                      setCode(e.target.value.replace(/\D/g, '').slice(0, 6));
                      setCodeError(false);
                    }}
                    onKeyDown={(e) => e.key === 'Enter' && verify()}
                    className="absolute inset-0 cursor-text opacity-0"
                    autoFocus
                  />
                </label>
                {codeError && (
                  <div className="mt-3">
                    <FieldError message="Kod noto'g'ri. Qaytadan kiriting." />
                  </div>
                )}

                <Button className="mt-6 h-12 w-full rounded-[12px] text-[15px]" onClick={verify} disabled={busy || code.length !== 6}>
                  {busy && <Loader2 className="animate-spin" />} Tasdiqlash va davom etish
                </Button>

                <div className="mt-6 text-center text-[14px] text-muted-foreground">
                  {seconds > 0 ? (
                    <>
                      Kodni qayta yuborish: <span className="font-semibold text-foreground tabular">0:{String(seconds).padStart(2, '0')}</span>
                    </>
                  ) : (
                    <>
                      Kod kelmadimi?{' '}
                      <button type="button" onClick={sendCode} className="font-medium text-[var(--color-primary-hex)] hover:underline">
                        Qayta yuborish
                      </button>
                    </>
                  )}
                </div>
                <button
                  type="button"
                  className="mx-auto mt-3 flex items-center gap-1.5 text-[14px] font-medium text-muted-foreground transition hover:text-foreground"
                  onClick={() => setPending(null)}
                >
                  <ArrowLeft className="size-4" /> Boshqa hisob bilan kirish
                </button>
              </div>
            )}
          </div>
        </main>

        <AuthFooter />
      </div>

      {/* o'ng: ko'k panel */}
      <ShowcasePanel />

      <Dialog open={provider !== null} onOpenChange={(o) => !o && setProvider(null)}>
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle>{provider === 'oneid' ? 'OneID orqali kirish' : 'E-IMZO kaliti bilan kirish'} (demo)</DialogTitle>
            <DialogDescription>
              {provider === 'oneid' ? "Haqiqiy OneID integratsiyasi 2-bosqichda. Demo uchun foydalanuvchini tanlang." : "Demo: kompyuterdagi ERI kalitlari ro'yxati imitatsiyasi."}
            </DialogDescription>
          </DialogHeader>
          <div className="divide-y overflow-hidden rounded-[12px] border">
            {users.map((u) => (
              <button
                key={u.id}
                className="flex w-full items-center gap-3 px-3 py-2.5 text-left text-sm transition hover:bg-[var(--color-subtle)]"
                disabled={busy}
                onClick={() => {
                  const via = provider === 'eimzo' ? 'eimzo' : 'oneid';
                  setProvider(null);
                  void finishDemo(u, via);
                }}
              >
                <OrgAvatar name={u.fullName} size="sm" />
                <span className="min-w-0 flex-1">
                  <span className="block truncate font-medium">{u.fullName}</span>
                  <span className="block truncate text-xs text-muted-foreground">{provider === 'eimzo' ? `STIR: 3${u.id.length}${u.login.length}0417${u.fullName.length}` : u.position}</span>
                </span>
                {provider === 'eimzo' ? <KeyRound className="size-4 shrink-0 text-[var(--tone-green-fg)]" /> : <ShieldCheck className="size-4 shrink-0 text-[var(--tone-sky-fg)]" />}
              </button>
            ))}
          </div>
        </DialogContent>
      </Dialog>
    </div>
  );
}
