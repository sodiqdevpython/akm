'use client';

// B3. Yangi e'lon — 5 qadamli wizard (Trendora stepper: raqamli doiralar, punktir bog'lovchilar, sticky pastki panel).
// ?edit=<id> — qoralamani tahrirlash, ?from=<id> — mavjud e'lon sozlamalaridan nusxa (yangi qoralama).

import { Suspense, useMemo, useState, type ReactNode } from 'react';
import Link from 'next/link';
import { useRouter, useSearchParams } from 'next/navigation';
import { AlertCircle, Bell, Building2, CalendarClock, CalendarRange, Check, ChevronLeft, ChevronRight, ClipboardCheck, Clock, Eye, FileStack, Globe2, Layers, Loader2, MapPinned, Megaphone, Pencil, Save, Search, Users, X } from 'lucide-react';
import { toast } from 'sonner';
import { addDays, format } from 'date-fns';
import type { Campaign, OrgLevel, PeriodKey, ReportTemplate } from '@/types';
import { cn } from '@/lib/utils';
import { fmtDateTime } from '@/lib/format';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Checkbox } from '@/components/ui/checkbox';
import { RadioGroup, RadioGroupItem } from '@/components/ui/radio-group';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { Dialog, DialogContent, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { PageHeader } from '@/components/common/PageHeader';
import { Callout, IconTile, OrgAvatar } from '@/components/common/visual';
import { ErrorState, IconHalo, PageSkeleton } from '@/components/common/states';
import { ConfirmDialog } from '@/components/report/dialogs';
import { ReportGrid } from '@/components/grid/ReportGrid';
import { useCampaign, useCampaigns, useHydrated, useOrgs, useRegions, useTemplates } from '@/services/hooks';
import { useDb } from '@/services/store';
import { audienceOrgs, campaignsApi, periodCampaign, publishPlan, type CampaignDraft } from '@/services/api';
import { getModel } from '@/lib/validation/engine';
import { parsePeriod, periodTitle, suggestCampaignTitle } from '@/lib/periods';

const STEPS = ['Davr va nom', 'Shakllar', 'Qamrov', 'Muddat', "Ko'rib chiqish"];
const STEP_META: { icon: ReactNode; hint: string }[] = [
  { icon: <CalendarRange />, hint: "Hisobot qaysi davr uchun yig'ilishini tanlang — nom avtomatik taklif qilinadi." },
  { icon: <FileStack />, hint: "AKMlar to'ldiradigan hisobot shakllarini belgilang." },
  { icon: <Users />, hint: "Hisobot qaysi tashkilotlarga yuborilishini aniqlang." },
  { icon: <CalendarClock />, hint: 'Ochilish sanasi, topshirish muddati, eslatmalar va kechikish jarimasi.' },
  { icon: <ClipboardCheck />, hint: "Hammasini tekshiring — so'ng qoralama sifatida saqlang yoki darhol yuboring." },
];
const AUD_MODES = [
  ['all', 'Barcha AKMlar', 'Barcha viloyat va tuman AKMlari', Globe2],
  ['levels', 'Darajalar', 'Faqat viloyat yoki tuman darajasi', Layers],
  ['regions', 'Hududlar', 'Tanlangan hududlar bo\'yicha', MapPinned],
  ['orgs', 'Alohida tashkilotlar', "Ro'yxatdan qo'lda belgilash", Building2],
] as const;

const toLocal = (d: Date) => format(d, "yyyy-MM-dd'T'HH:mm");
const toIso = (local: string) => `${local}:00+05:00`;
/** "2026-10-24T18:00" → "24.10.2026 18:00" (xulosa va tasdiq oynasi uchun) */
const showLocal = (local: string) => fmtDateTime(toIso(local));

type PeriodKind = 'Q1' | 'Q2' | 'Q3' | 'Q4' | 'H1' | 'H2' | 'Y';
const periodOf = (year: number, kind: PeriodKind) => (kind === 'Y' ? `${year}-Y` : `${year}-${kind}`) as PeriodKey;
function splitPeriod(p: PeriodKey): { year: number; kind: PeriodKind } {
  const { year, kind, n } = parsePeriod(p);
  return { year, kind: (kind === 'Y' ? 'Y' : `${kind}${n}`) as PeriodKind };
}
/** Shu turdagi keyingi davr (nusxa uchun: odatda keyingi chorak / yarim yil / yil) */
function nextPeriod(p: PeriodKey): PeriodKey {
  const { year, kind, n } = parsePeriod(p);
  if (kind === 'Y') return `${year + 1}-Y` as PeriodKey;
  const max = kind === 'Q' ? 4 : 2;
  return (n < max ? `${year}-${kind}${n + 1}` : `${year + 1}-${kind}1`) as PeriodKey;
}

/** Har bir shakl kodidan eng yuqori versiyasi (ro'yxat tartibi saqlanadi) */
function latestPerCode(list: ReportTemplate[]): ReportTemplate[] {
  const best = new Map<string, ReportTemplate>();
  for (const t of list) if ((best.get(t.code)?.version ?? -Infinity) < t.version) best.set(t.code, t);
  return list.filter((t) => best.get(t.code) === t);
}

/** Bir nechta versiyasi tanlangan birinchi shakl kodi (bo'lmasa null) */
function duplicateCode(list: ReportTemplate[]): string | null {
  const seen = new Set<string>();
  for (const t of list) {
    if (seen.has(t.code)) return t.code;
    seen.add(t.code);
  }
  return null;
}

export default function NewCampaignPage() {
  return (
    <Suspense fallback={<PageSkeleton />}>
      <WizardLoader />
    </Suspense>
  );
}

/** Tahrirlash / nusxa manbasini kutadi (qoralamalar do'kon tiklangandan keyin paydo bo'ladi) */
function WizardLoader() {
  const params = useSearchParams();
  const editId = params.get('edit');
  const fromId = params.get('from');
  const hydrated = useHydrated();
  const source = useCampaign(editId ?? fromId);
  if (!editId && !fromId) return <Wizard />;
  if (!source) return hydrated ? <ErrorState title="Hisobot yuborish topilmadi" description="Havola noto'g'ri yoki hisobot yuborish o'chirilgan." /> : <PageSkeleton />;
  if (editId && source.status !== 'draft') return <ErrorState title="Tahrirlab bo'lmaydi" description="Faqat qoralama hisobot yuborishni tahrirlash mumkin — yuborilganidan nusxa oling." />;
  return <Wizard key={source.id} source={source} editId={editId ?? undefined} />;
}

function Wizard({ source, editId }: { source?: Campaign; editId?: string }) {
  const router = useRouter();
  const templates = useTemplates();
  const regions = useRegions();
  const orgs = useOrgs();
  const settings = useDb((s) => s.settings);
  const [step, setStep] = useState(0);
  const [busy, setBusy] = useState(false);
  const [preview, setPreview] = useState<ReportTemplate | null>(null);
  const [confirmPublish, setConfirmPublish] = useState(false);
  const campaigns = useCampaigns();
  const editing = Boolean(editId);

  // boshlang'ich qiymatlar: tahrirlashda — qoralamaning o'zi, nusxada — manba sozlamalari keyingi davr bilan
  const [init] = useState(() => {
    if (!source) return null;
    const p = editing ? source.period : nextPeriod(source.period);
    const aud = source.audience;
    const audMode: 'all' | 'levels' | 'regions' | 'orgs' = aud.orgIds?.length ? 'orgs' : aud.regionIds?.length ? 'regions' : aud.levels.length < 2 ? 'levels' : 'all';
    const all = useDb.getState().templates;
    const codes = new Set(source.templateIds.map((x) => all[x.templateId]?.code).filter(Boolean));
    return { ...splitPeriod(p), audMode, codes, ids: new Set(source.templateIds.map((x) => x.templateId)) };
  });

  const [year, setYear] = useState(init?.year ?? 2026);
  const [kind, setKind] = useState<PeriodKind>(init?.kind ?? 'Q3');
  const period = periodOf(year, kind);
  const [title, setTitle] = useState(editing ? source!.title : '');
  const [titleTouched, setTitleTouched] = useState(editing);
  const shownTitle = titleTouched ? title : suggestCampaignTitle(period);
  // bir davr uchun bitta faol e'lon: ikkinchisi birinchisini indekslarda yashirib qo'yadi
  const taken = periodCampaign(campaigns, period, editId);

  const published = useMemo(() => templates.filter((t) => t.status === 'published').sort((a, b) => a.code.localeCompare(b.code, 'uz', { numeric: true })), [templates]);
  const periodicity = kind.startsWith('Q') ? 'quarter' : kind.startsWith('H') ? 'half_year' : 'year';
  // nusxa: shu shakl kodlarining hozirgi e'lon qilingan versiyalari; tahrirlash: aynan tanlangan versiyalar
  // bir e'londa har bir shakl (kod) faqat bitta versiyada: hisobot id'si `sub-${e'lon}-${tashkilot}-${kod}`
  const [picked, setPicked] = useState<Set<string> | null>(() => (init ? new Set((editing ? published.filter((t) => init.ids.has(t.id)) : latestPerCode(published.filter((t) => init.codes.has(t.code)))).map((t) => t.id)) : null));
  const pickedSet = picked ?? new Set(latestPerCode(published.filter((t) => periodicity !== 'quarter' || t.periodicity === 'quarter')).map((t) => t.id));

  const [audMode, setAudMode] = useState<'all' | 'levels' | 'regions' | 'orgs'>(init?.audMode ?? 'all');
  const [levels, setLevels] = useState<OrgLevel[]>(source?.audience.levels ?? ['region', 'district']);
  const [regionIds, setRegionIds] = useState<string[]>(source?.audience.regionIds ?? []);
  const [orgIds, setOrgIds] = useState<string[]>(source?.audience.orgIds ?? []);
  const [orgQuery, setOrgQuery] = useState('');

  const now = new Date();
  const [opensAt, setOpensAt] = useState(editing ? source!.opensAt.slice(0, 16) : toLocal(new Date(now.getFullYear(), now.getMonth(), now.getDate() + 1, 9)));
  const [deadline, setDeadline] = useState(editing ? source!.deadline.slice(0, 16) : toLocal(new Date(addDays(now, 11).setHours(18, 0, 0, 0))));
  const [reminders, setReminders] = useState<number[]>(source?.reminders ?? [3, 1]);
  const [late, setLate] = useState({ ...(source?.latePolicy ?? settings.late) });

  const audience: CampaignDraft['audience'] = useMemo(() => {
    if (audMode === 'orgs') return { levels: ['region', 'district'], orgIds };
    if (audMode === 'regions') return { levels, regionIds };
    if (audMode === 'levels') return { levels };
    return { levels: ['region', 'district'] };
  }, [audMode, levels, regionIds, orgIds]);
  const audCount = useMemo(() => audienceOrgs(audience).length, [audience]);

  const draft: CampaignDraft = {
    title: shownTitle,
    period,
    templateIds: published.filter((t) => pickedSet.has(t.id)).map((t) => ({ templateId: t.id, version: t.version })),
    audience,
    opensAt: toIso(opensAt),
    deadline: toIso(deadline),
    reminders,
    latePolicy: late,
  };

  const plan = publishPlan(draft);
  const dupCode = duplicateCode(published.filter((t) => pickedSet.has(t.id)));

  const stepErrors = [
    !shownTitle.trim() ? 'Nomni kiriting' : taken ? "Bu davr uchun hisobot yuborish allaqachon mavjud" : null,
    draft.templateIds.length === 0 ? 'Kamida bitta shakl tanlang' : dupCode ? `«${dupCode}» shaklining faqat bitta versiyasini tanlang` : null,
    audMode === 'orgs' && orgIds.length === 0
      ? 'Kamida bitta tashkilotni belgilang'
      : audMode === 'regions' && regionIds.length === 0
        ? 'Kamida bitta hududni belgilang'
        : audCount === 0
          ? "Qamrovda tashkilot yo'q"
          : null,
    deadline <= opensAt ? "Muddat ochilish sanasidan keyin bo'lishi kerak" : null,
    null,
  ];
  const stepError = stepErrors[step];
  // qoralama har qadamda saqlanishi mumkin — faqat barcha maydonlar to'g'ri bo'lsa
  const draftError = stepErrors.find(Boolean) ?? null;

  /** Xatoni chaqiruvchiga uzatadi (tasdiqlash oynasi ko'rsatadi) */
  const save = async (publish: boolean) => {
    let id: string;
    if (editId) {
      await campaignsApi.update(editId, draft);
      if (publish) await campaignsApi.publish(editId);
      id = editId;
    } else {
      id = await campaignsApi.create(draft, publish);
    }
    toast.success(publish ? `Yuborildi — ${plan.orgs} ta AKMga bildirishnoma yuborildi` : 'Qoralama saqlandi');
    router.push(`/manager/campaigns/${id}`);
  };
  const saveDraft = async () => {
    setBusy(true);
    try {
      await save(false);
    } catch (e) {
      toast.error((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const pickedTemplates = published.filter((t) => pickedSet.has(t.id));
  const meta = STEP_META[step];
  const last = step === STEPS.length - 1;

  return (
    <div className="relative mx-auto max-w-6xl space-y-6">
      {/* yopish tugmasi sarlavha bilan bir qatorda (mobilda ham alohida qatorga tushmaydi) */}
      <Button variant="outline" size="icon" className="absolute top-0 right-0 z-[1] rounded-full" aria-label="Yopish" title="Yopish — hisobot yuborishlar ro'yxatiga qaytish" onClick={() => router.push('/manager/campaigns')}>
        <X />
      </Button>
      <PageHeader
        eyebrow={`${step + 1}-qadam / ${STEPS.length}`}
        title={editing ? "Qoralamani tahrirlash" : source ? "Yangi hisobot yuborish (nusxa)" : "Yangi hisobot yuborish"}
        description={source && !editing ? `«${source.title}» sozlamalaridan nusxa — davr, muddat va qamrovni tekshiring.` : "Besh qadamda: davr va nom, shakllar, qamrov, muddat — so'ng ko'rib chiqib yuboring."}
        className="mb-0 pr-14"
      />

      <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_320px]">
        <section className="min-w-0 overflow-clip rounded-2xl border bg-card shadow-[var(--shadow-card)]">
          {/* stepper (Trendora): raqamli doiralar, punktir bog'lovchilar */}
          <nav aria-label="Qadamlar" className="overflow-x-auto border-b bg-secondary px-4 py-4 sm:px-5">
            <ol className="flex min-w-max items-center gap-1.5 sm:gap-3">
              {STEPS.map((s, i) => {
                const done = i < step;
                const active = i === step;
                return (
                  <li key={s} className="flex items-center gap-1.5 sm:gap-3">
                    <button
                      type="button"
                      onClick={() => done && setStep(i)}
                      disabled={!done && !active}
                      aria-current={active ? 'step' : undefined}
                      className={cn('group flex items-center gap-2 rounded-full text-[14px] whitespace-nowrap transition', done && 'cursor-pointer', !done && !active && 'cursor-default')}
                    >
                      <span
                        className={cn(
                          'flex size-6 shrink-0 items-center justify-center rounded-full text-[12px] font-semibold tabular transition',
                          active && 'brand-grad text-white ring-4 ring-[var(--color-primary-soft)]',
                          done && 'brand-grad text-white group-hover:brightness-110',
                          !done && !active && 'bg-[var(--chart-grid)] text-muted-foreground',
                        )}
                      >
                        {done ? <Check className="size-3.5" strokeWidth={3} /> : i + 1}
                      </span>
                      <span className={cn(active ? 'inline font-medium text-foreground' : 'hidden sm:inline', done && 'text-foreground group-hover:text-[var(--color-primary-hex)]', !done && !active && 'text-muted-foreground')}>{s}</span>
                    </button>
                    {i < STEPS.length - 1 && <span aria-hidden className={cn('h-px w-3 border-t border-dashed sm:w-8', done ? 'border-[var(--color-primary-hex)]' : 'border-[var(--color-text-faint)]')} />}
                  </li>
                );
              })}
            </ol>
          </nav>

          <div className="fade-in-up" key={step}>
            <div className="flex items-start gap-3 px-6 pt-6">
              <IconHalo className="-m-3 hidden shrink-0 sm:flex">{meta.icon}</IconHalo>
              <div className="min-w-0">
                <h2 className="text-[18px] leading-7 font-semibold tracking-[-0.01em]">{STEPS[step]}</h2>
                <p className="text-[14px] text-muted-foreground">{meta.hint}</p>
              </div>
            </div>
            <div className="px-6 pt-6 pb-8">
              {step === 0 && (
                <div className="space-y-6">
                  <div className="grid gap-5 md:grid-cols-[160px_1fr]">
                    <div className="space-y-2">
                      <Label>Yil</Label>
                      <Select value={String(year)} onValueChange={(v) => setYear(Number(v))}>
                        <SelectTrigger className="w-full">
                          <SelectValue />
                        </SelectTrigger>
                        <SelectContent>
                          {[...new Set([2025, 2026, 2027, year])].sort().map((y) => (
                            <SelectItem key={y} value={String(y)}>
                              {y}
                            </SelectItem>
                          ))}
                        </SelectContent>
                      </Select>
                    </div>
                    <div className="min-w-0 space-y-2">
                      <Label>Davr</Label>
                      <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                        {(['Q1', 'Q2', 'Q3', 'Q4', 'H1', 'H2', 'Y'] as const).map((k) => {
                          const busyPeriod = periodCampaign(campaigns, periodOf(year, k), editId);
                          return (
                            <button
                              key={k}
                              type="button"
                              onClick={() => setKind(k)}
                              aria-pressed={kind === k}
                              title={busyPeriod ? `Band: «${busyPeriod.title}»` : undefined}
                              className={cn(
                                'flex h-10 items-center justify-between gap-2 rounded-[10px] border px-3 text-left text-[14px] shadow-[var(--shadow-xs)] transition',
                                kind === k ? (busyPeriod ? 'border-destructive bg-[var(--tone-rose-bg)] text-[var(--tone-rose-fg)] ring-1 ring-destructive' : SELECTED) : 'border-input bg-card hover:bg-secondary',
                                busyPeriod && kind !== k && 'text-muted-foreground',
                              )}
                            >
                              {k === 'Y' ? 'Yillik' : k.startsWith('Q') ? `${k[1]}-chorak` : `${k[1]}-yarim yil`}
                              {busyPeriod ? (
                                <span className="inline-flex h-5 shrink-0 items-center rounded-full bg-[var(--tone-slate-bg)] px-1.5 text-[11px] font-medium text-[var(--tone-slate-fg)]">band</span>
                              ) : (
                                kind === k && <Check className="size-4 shrink-0" />
                              )}
                            </button>
                          );
                        })}
                      </div>
                    </div>
                  </div>
                  <div className="space-y-2">
                    <Label>Hisobot yuborish nomi</Label>
                    <Input
                      value={shownTitle}
                      onChange={(e) => {
                        setTitleTouched(true);
                        setTitle(e.target.value);
                      }}
                    />
                    <div className="text-[13px] text-muted-foreground">Davrdan avtomatik taklif qilinadi · {periodTitle(period)}</div>
                  </div>
                  {taken && (
                    <Callout
                      tone="danger"
                      title={`${periodTitle(period)} uchun hisobot yuborish allaqachon mavjud`}
                      action={
                        <Button asChild variant="outline" size="sm">
                          <Link href={`/manager/campaigns/${taken.id}`}>Mavjud hisobot yuborishni ochish</Link>
                        </Button>
                      }
                    >
                      «{taken.title}» ({taken.status === 'closed' ? 'yopilgan' : "yuborilgan"}). Bir davr uchun faqat bitta hisobot yuborish bo&apos;lishi mumkin — aks holda statistikada biri ikkinchisini yashiradi.
                      Boshqa davrni tanlang yoki muddatni mavjud hisobot yuborishda uzaytiring.
                    </Callout>
                  )}
                </div>
              )}

              {step === 1 && (
                <div className="space-y-4">
                  <Callout tone="info">Faqat tayyor (nashr qilingan) shakllar ko&apos;rsatiladi. Hisobot yuborish aniq versiyaga bog&apos;lanadi — keyingi tahrirlar unga ta&apos;sir qilmaydi.</Callout>
                  <div className="flex flex-wrap items-center justify-between gap-2 text-[13px] text-muted-foreground">
                    <span>
                      Tanlangan: <b className="font-semibold text-foreground tabular">{pickedTemplates.length}</b> / {published.length}
                    </span>
                    <span className="flex gap-1">
                      <Button variant="ghost" size="sm" onClick={() => setPicked(new Set(latestPerCode(published).map((t) => t.id)))}>
                        Barchasini tanlash
                      </Button>
                      <Button variant="ghost" size="sm" onClick={() => setPicked(new Set())}>
                        Tozalash
                      </Button>
                    </span>
                  </div>
                  <ul className="grid gap-3 sm:grid-cols-2">
                    {published.map((t) => {
                      const on = pickedSet.has(t.id);
                      return (
                        <li key={t.id}>
                          <label className={cn('flex h-full cursor-pointer items-start gap-3 rounded-xl border px-3.5 py-3 shadow-[var(--shadow-xs)] transition', on ? SELECTED : 'bg-card hover:bg-secondary/60')}>
                            <Checkbox
                              className="mt-0.5"
                              checked={on}
                              onCheckedChange={(v) => {
                                const n = new Set(pickedSet);
                                if (v) {
                                  // shu shaklning boshqa versiyasi tanlangan bo'lsa — almashtiriladi
                                  for (const o of published) if (o.code === t.code) n.delete(o.id);
                                  n.add(t.id);
                                } else n.delete(t.id);
                                setPicked(n);
                              }}
                            />
                            <span className={cn('flex h-6 min-w-9 shrink-0 items-center justify-center rounded-md px-1.5 font-mono text-[11.5px] font-semibold', on ? 'bg-card text-[var(--color-primary-hex)]' : 'bg-[var(--tone-slate-bg)] text-[var(--tone-slate-fg)]')}>{t.code}</span>
                            <span className="min-w-0 flex-1">
                              <span className="block text-[14px] leading-snug font-medium text-foreground">{t.title}</span>
                              <span className="text-[12.5px] text-muted-foreground">
                                v{t.version} · {t.periodicity === 'quarter' ? 'choraklik' : t.periodicity === 'half_year' ? 'yarim yillik' : 'yillik'}
                              </span>
                            </span>
                            <Button
                              size="icon-sm"
                              variant="ghost"
                              aria-label="Shaklni ko'rish"
                              title="Ko'rish"
                              className="-my-1 text-muted-foreground"
                              onClick={(e) => {
                                e.preventDefault();
                                setPreview(t);
                              }}
                            >
                              <Eye />
                            </Button>
                          </label>
                        </li>
                      );
                    })}
                  </ul>
                </div>
              )}

              {step === 2 && (
                <div className="space-y-5">
                  <RadioGroup value={audMode} onValueChange={(v) => setAudMode(v as typeof audMode)} className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
                    {AUD_MODES.map(([v, l, d, Icon]) => (
                      <label key={v} className={cn('flex cursor-pointer flex-col gap-3 rounded-xl border p-3.5 text-[14px] shadow-[var(--shadow-xs)] transition', audMode === v ? SELECTED : 'bg-card hover:bg-secondary/60')}>
                        <span className="flex items-center justify-between gap-2">
                          <IconTile icon={<Icon />} tone={audMode === v ? 'rose' : 'slate'} size="sm" />
                          <RadioGroupItem value={v} />
                        </span>
                        <span>
                          <span className="block font-medium text-foreground">{l}</span>
                          <span className="block text-[12.5px] text-muted-foreground">{d}</span>
                        </span>
                      </label>
                    ))}
                  </RadioGroup>
                  {(audMode === 'levels' || audMode === 'regions') && (
                    <div className="flex flex-wrap gap-x-6 gap-y-2 rounded-xl border bg-[var(--color-subtle)] px-4 py-3 text-[14px]">
                      {(['region', 'district'] as const).map((l) => (
                        <label key={l} className="flex cursor-pointer items-center gap-2">
                          <Checkbox checked={levels.includes(l)} onCheckedChange={(v) => setLevels(v ? [...levels, l] : levels.filter((x) => x !== l))} />
                          {l === 'region' ? 'Viloyat AKMlar' : 'Tuman (shahar) AKMlar'}
                        </label>
                      ))}
                    </div>
                  )}
                  {audMode === 'regions' && (
                    <div className="flex flex-wrap gap-2">
                      {regions.map((r) => {
                        const on = regionIds.includes(r.id);
                        return (
                          <button
                            key={r.id}
                            type="button"
                            onClick={() => setRegionIds(on ? regionIds.filter((x) => x !== r.id) : [...regionIds, r.id])}
                            aria-pressed={on}
                            className={cn('inline-flex h-8 items-center gap-1.5 rounded-full border px-3 text-[13px] font-medium transition', on ? SELECTED : 'border-input bg-card text-foreground hover:bg-secondary')}
                          >
                            {on && <Check className="size-3.5" />}
                            {r.shortName}
                          </button>
                        );
                      })}
                    </div>
                  )}
                  {audMode === 'orgs' && (
                    <div className="space-y-2">
                      <div className="relative">
                        <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground" />
                        <Input placeholder="Tashkilot qidirish…" value={orgQuery} onChange={(e) => setOrgQuery(e.target.value)} className="pl-9" />
                      </div>
                      <ul className="max-h-72 divide-y overflow-y-auto rounded-xl border">
                        {orgs
                          .filter((o) => o.level !== 'national' && o.status === 'active' && (!orgQuery || o.name.toLowerCase().includes(orgQuery.toLowerCase())))
                          .slice(0, 80)
                          .map((o) => (
                            <li key={o.id}>
                              <label className="flex cursor-pointer items-center gap-3 px-3.5 py-2 text-[14px] hover:bg-secondary/60">
                                <Checkbox checked={orgIds.includes(o.id)} onCheckedChange={(v) => setOrgIds(v ? [...orgIds, o.id] : orgIds.filter((x) => x !== o.id))} />
                                <OrgAvatar name={o.name} size="sm" />
                                <span className="min-w-0 flex-1 truncate">{o.shortName}</span>
                                <span className="shrink-0 text-[12.5px] text-muted-foreground">{regions.find((r) => r.id === o.regionId)?.shortName}</span>
                              </label>
                            </li>
                          ))}
                      </ul>
                    </div>
                  )}
                  <div className="flex items-center gap-3 rounded-xl border bg-[var(--color-subtle)] px-4 py-3 text-[14px]">
                    <IconTile icon={<Users />} tone="rose" size="sm" />
                    <span>
                      Natija: <b className="font-semibold tabular">{audCount}</b> ta tashkilot qamrab olinadi
                    </span>
                  </div>
                </div>
              )}

              {step === 3 && (
                <div className="space-y-6">
                  <div className="grid gap-5 md:grid-cols-2">
                    <div className="space-y-2">
                      <Label>Ochilish sanasi</Label>
                      <Input type="datetime-local" value={opensAt} onChange={(e) => setOpensAt(e.target.value)} />
                    </div>
                    <div className="space-y-2">
                      <Label>Topshirish muddati</Label>
                      <Input type="datetime-local" value={deadline} onChange={(e) => setDeadline(e.target.value)} aria-invalid={deadline <= opensAt || undefined} />
                    </div>
                  </div>
                  <div className="space-y-2">
                    <Label>Eslatmalar (muddatdan oldin)</Label>
                    <div className="flex flex-wrap gap-2">
                      {[7, 3, 1].map((d) => {
                        const on = reminders.includes(d);
                        return (
                          <label key={d} className={cn('flex h-10 cursor-pointer items-center gap-2 rounded-[10px] border px-3 text-[14px] shadow-[var(--shadow-xs)] transition', on ? SELECTED : 'border-input bg-card hover:bg-secondary')}>
                            <Checkbox checked={on} onCheckedChange={(v) => setReminders(v ? [...reminders, d].sort((a, b) => b - a) : reminders.filter((x) => x !== d))} />
                            <Bell className="size-3.5" /> {d} kun oldin
                          </label>
                        );
                      })}
                    </div>
                  </div>
                  <div className="space-y-3 rounded-xl border bg-[var(--color-subtle)] p-4">
                    <div className="flex items-center gap-2 text-[14px] font-medium">
                      <Clock className="size-4 text-muted-foreground" /> Kechikish jarimasi
                    </div>
                    <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                      <label className="space-y-1.5">
                        <span className="text-[13px] text-muted-foreground">kuniga (ball)</span>
                        <Input type="number" min={0} value={late.perDay} onChange={(e) => setLate({ ...late, perDay: Number(e.target.value) })} />
                      </label>
                      <label className="space-y-1.5">
                        <span className="text-[13px] text-muted-foreground">maksimum</span>
                        <Input type="number" min={0} value={late.cap} onChange={(e) => setLate({ ...late, cap: Number(e.target.value) })} />
                      </label>
                      <label className="space-y-1.5">
                        <span className="text-[13px] text-muted-foreground">imtiyoz (kun)</span>
                        <Input type="number" min={0} value={late.graceDays} onChange={(e) => setLate({ ...late, graceDays: Number(e.target.value) })} />
                      </label>
                    </div>
                  </div>
                </div>
              )}

              {step === 4 && (
                <div className="space-y-5">
                  <dl className="grid gap-3 text-[14px] md:grid-cols-2">
                    <Row k="Nomi" v={draft.title} onEdit={() => setStep(0)} />
                    <Row k="Davr" v={periodTitle(period)} onEdit={() => setStep(0)} />
                    <Row k="Shakllar" v={pickedTemplates.map((t) => `${t.code} (v${t.version})`).join(', ')} onEdit={() => setStep(1)} />
                    <Row k="Qamrov" v={`${audCount} ta tashkilot`} onEdit={() => setStep(2)} />
                    <Row k="Ochiladi" v={showLocal(opensAt)} onEdit={() => setStep(3)} />
                    <Row k="Muddat" v={showLocal(deadline)} onEdit={() => setStep(3)} />
                    <Row k="Eslatmalar" v={reminders.map((r) => `${r} kun oldin`).join(', ') || '—'} onEdit={() => setStep(3)} />
                    <Row k="Kechikish" v={`kuniga −${late.perDay}, maks −${late.cap}, imtiyoz ${late.graceDays} kun`} onEdit={() => setStep(3)} />
                  </dl>
                  <Callout tone="info" title="Yuborilganda nima bo'ladi?">
                    {plan.orgs} ta AKM uchun jami {plan.reports.length} ta hisobot yaratiladi va AKMlarga bildirishnoma yuboriladi. Ball sozlamalari shu paytdagi holatda qotiriladi.
                    {opensAt > toLocal(now) && ` Ochilish sanasigacha (${showLocal(opensAt)}) hisobot yuborish «rejalashtirilgan» bo'ladi — AKMlar yubora olmaydi.`}
                  </Callout>
                </div>
              )}
            </div>
          </div>

          {/* pastki panel (sticky) */}
          {/* manfiy bottom = asosiy maydonning pastki paddingi — panel ko'rinish chegarasiga yopishadi, ostidan kontent ko'rinmaydi */}
          <div className="sticky -bottom-4 z-10 flex flex-wrap items-center justify-between gap-2 border-t bg-card/95 px-4 py-3.5 backdrop-blur supports-[backdrop-filter]:bg-card/85 sm:gap-3 sm:px-6 sm:py-4 md:-bottom-6 lg:-bottom-10">
            <Button variant="outline" onClick={() => (step ? setStep(step - 1) : router.push('/manager/campaigns'))}>
              <ChevronLeft /> {step ? 'Orqaga' : 'Bekor qilish'}
            </Button>
            <div className="flex flex-1 flex-wrap items-center justify-end gap-2 sm:gap-2.5">
              {stepError && (
                <span className="inline-flex items-center gap-1.5 text-[13px] text-destructive">
                  <AlertCircle className="size-4" /> {stepError}
                </span>
              )}
              <Button variant="outline" onClick={saveDraft} disabled={busy || Boolean(draftError)} title={draftError ?? "Qoralama sifatida saqlash — keyinroq yuborish mumkin"} aria-label="Qoralama sifatida saqlash" className="max-sm:w-10 max-sm:px-0">
                <Save /> <span className="hidden sm:inline">Qoralama sifatida saqlash</span>
              </Button>
              {!last ? (
                <Button onClick={() => setStep(step + 1)} disabled={Boolean(stepError)}>
                  Davom etish <ChevronRight />
                </Button>
              ) : (
                <Button onClick={() => setConfirmPublish(true)} disabled={busy || Boolean(draftError)} title={draftError ?? undefined}>
                  {busy ? <Loader2 className="animate-spin" /> : <Megaphone />} Yuborish
                </Button>
              )}
            </div>
          </div>
        </section>

        {/* qoralama xulosasi */}
        <aside className="min-w-0 lg:sticky lg:top-4 lg:self-start">
          <section className="rounded-2xl border bg-card shadow-[var(--shadow-card)]">
            <div className="flex min-h-[60px] items-center gap-2.5 border-b px-5 py-3">
              <div className="min-w-0">
                <h2 className="text-[16px] leading-6 font-semibold tracking-[-0.01em]">Yuborish xulosasi</h2>
                <p className="text-[13px] text-muted-foreground">To&apos;ldirilgan sari yangilanadi</p>
              </div>
            </div>
            <ul className="space-y-4 p-5 text-[14px]">
              <SummaryItem icon={<CalendarRange />} label="Davr va nom" done={step > 0}>
                <div className="font-medium">{shownTitle || '—'}</div>
                <div className="text-[13px] text-muted-foreground">{periodTitle(period)}</div>
              </SummaryItem>
              <SummaryItem icon={<FileStack />} label={`Shakllar (${pickedTemplates.length})`} done={step > 1}>
                {pickedTemplates.length ? (
                  <div className="mt-1 flex flex-wrap gap-1">
                    {pickedTemplates.map((t) => (
                      <span key={t.id} className="rounded-md bg-[var(--tone-slate-bg)] px-1.5 py-px font-mono text-[11.5px] font-semibold text-[var(--tone-slate-fg)]">
                        {t.code}
                      </span>
                    ))}
                  </div>
                ) : (
                  <div className="text-[13px] text-destructive">tanlanmagan</div>
                )}
              </SummaryItem>
              <SummaryItem icon={<Users />} label="Qamrov" done={step > 2}>
                <div>
                  <b className="font-semibold tabular">{audCount}</b> ta tashkilot
                </div>
                <div className="text-[13px] text-muted-foreground">{AUD_MODES.find(([v]) => v === audMode)?.[1]}</div>
              </SummaryItem>
              <SummaryItem icon={<CalendarClock />} label="Muddat" done={step > 3}>
                <div className="text-[13px] tabular">
                  {showLocal(opensAt)} → <b className="font-semibold">{showLocal(deadline)}</b>
                </div>
                <div className="text-[13px] text-muted-foreground">Eslatma: {reminders.length ? reminders.map((r) => `${r} kun`).join(', ') : "yo'q"}</div>
              </SummaryItem>
            </ul>
            <div className="flex items-center justify-between gap-2 border-t px-5 py-3.5 text-[13px] text-muted-foreground">
              <span>Yaratiladigan hisobotlar</span>
              <b className="text-[16px] font-semibold text-foreground tabular">{plan.reports.length}</b>
            </div>
          </section>
        </aside>
      </div>

      <ConfirmDialog
        open={confirmPublish}
        onOpenChange={setConfirmPublish}
        title="Yuborishni tasdiqlang"
        description={`${plan.orgs} ta AKM, ${plan.reports.length} ta hisobot yaratiladi.`}
        confirm="Yuborish"
        confirmIcon={<Megaphone />}
        onConfirm={() => save(true)}
      >
        <ul className="space-y-1.5 rounded-xl border bg-[var(--color-subtle)] px-4 py-3 text-[13px]">
          <li>
            <span className="text-muted-foreground">Davr:</span> {periodTitle(period)}
          </li>
          <li>
            <span className="text-muted-foreground">Shakllar:</span> {pickedTemplates.map((t) => t.code).join(', ')}
          </li>
          <li>
            <span className="text-muted-foreground">Muddat:</span> {showLocal(deadline)}
          </li>
          <li className="text-muted-foreground">Yuboringach davr, shakllar va qamrovni o&apos;zgartirib bo&apos;lmaydi; AKMlarga bildirishnoma yuboriladi.</li>
        </ul>
      </ConfirmDialog>

      <Dialog open={Boolean(preview)} onOpenChange={(o) => !o && setPreview(null)}>
        <DialogContent className="max-w-[95vw] sm:max-w-6xl">
          <DialogHeader>
            <DialogTitle>
              {preview?.code}. {preview?.title} (v{preview?.version})
            </DialogTitle>
          </DialogHeader>
          {preview && <ReportGrid template={preview} model={getModel(preview)} values={{}} resolved={{}} findings={[]} readOnly maxHeight="65vh" />}
        </DialogContent>
      </Dialog>
    </div>
  );
}

/** Tanlangan variant uslubi (ko'k, Trendora) */
const SELECTED = 'border-[var(--color-primary-hex)] bg-[var(--color-primary-soft)] text-[var(--color-primary-hex)] ring-1 ring-[var(--color-primary-hex)]';

function Row({ k, v, onEdit }: { k: string; v: string; onEdit?: () => void }) {
  return (
    <div className="group flex min-w-0 items-start gap-2 rounded-xl border bg-[var(--color-subtle)] px-4 py-3">
      <div className="min-w-0 flex-1">
        <dt className="mono-label">{k}</dt>
        <dd className="mt-0.5 font-medium break-words">{v}</dd>
      </div>
      {onEdit && (
        <Button variant="ghost" size="icon-xs" onClick={onEdit} aria-label={`${k}ni tahrirlash`} title="Tahrirlash" className="text-muted-foreground opacity-70 group-hover:opacity-100">
          <Pencil />
        </Button>
      )}
    </div>
  );
}

function SummaryItem({ icon, label, done, children }: { icon: ReactNode; label: string; done: boolean; children: ReactNode }) {
  return (
    <li className="flex gap-3">
      <span className={cn('mt-0.5 flex size-7 shrink-0 items-center justify-center rounded-full [&_svg]:size-3.5', done ? 'brand-grad text-white' : 'bg-secondary text-muted-foreground')}>{done ? <Check strokeWidth={3} /> : icon}</span>
      <div className="min-w-0 flex-1">
        <div className="mono-label">{label}</div>
        {children}
      </div>
    </li>
  );
}
