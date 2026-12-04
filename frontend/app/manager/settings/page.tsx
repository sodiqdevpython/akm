'use client';

// B8. Qoidalar va ball sozlamalari (global). O'zgarish faqat keyingi e'lonlarga ta'sir qiladi.
// Trendora «Settings» joylashuvi: chapda vertikal bo'limlar, o'ngda «sarlavha + izoh | maydonlar» qatorlari.

import { Suspense, useState, type ReactNode } from 'react';
import { useSearchParams } from 'next/navigation';
import { AlertCircle, Calculator, Clock, Gauge, Loader2, Save, Scale, ShieldAlert, Sparkles } from 'lucide-react';
import { toast } from 'sonner';
import type { ScoringSettings, Severity } from '@/types';
import { cn } from '@/lib/utils';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { PageHeader } from '@/components/common/PageHeader';
import { SeverityBadge } from '@/components/common/badges';
import { Callout } from '@/components/common/visual';
import { useDb } from '@/services/store';
import { useTemplates } from '@/services/hooks';
import { settingsApi } from '@/services/api';
import { DEFAULT_TEMPLATE_WEIGHT, nonNegative, settingsProblems, templateWeight, type SettingsProblem } from '@/services/scoringConfig';
import { useUnsavedChangesGuard } from '@/components/constructor/ConfirmDialog';
import { PageSkeleton } from '@/components/common/states';
import { fmtDateTime, fmtNum } from '@/lib/format';

const SEV_HINT: Record<Severity, string> = {
  block: "Yuborib bo'lmaydi — ball ayirilmaydi",
  error: 'Yuborish mumkin, ball ayiriladi',
  warning: 'Izoh bilan asoslash mumkin',
  info: 'Faqat diqqat uchun',
};
const WEIGHT_COLORS = ['bg-[var(--series-1)]', 'bg-[var(--series-2)]', 'bg-[var(--series-3)]', 'bg-[var(--series-4)]', 'bg-[var(--chart-3)]', 'bg-[var(--chart-6)]', 'bg-violet-500', 'bg-sky-500', 'bg-rose-400', 'bg-teal-500', 'bg-slate-400', 'bg-lime-500'];

type TabKey = 'severity' | 'limits' | 'weights' | 'quality' | 'formula';
const TABS: { key: TabKey; label: string; icon: ReactNode; title: string; description: string }[] = [
  { key: 'severity', label: 'Jiddiylik', icon: <ShieldAlert />, title: 'Jiddiylik ayirmalari', description: "Har bir topilma uchun ayiriladigan standart ball (qoidada boshqacha ko'rsatilmagan bo'lsa)" },
  { key: 'limits', label: 'Cheklovlar va jarimalar', icon: <Gauge />, title: 'Cheklovlar va jarimalar', description: 'Ayirmalarning yuqori chegarasi, kechikish va qaytarish jarimalari' },
  { key: 'weights', label: 'Shakllar vaznlari', icon: <Scale />, title: 'Shakllar vaznlari', description: "Hisobot yuborish bo'yicha AKM bali — shakl ballarining vaznli o'rtachasi" },
  { key: 'quality', label: 'Sifat indeksi', icon: <Sparkles />, title: 'Sifat indeksi', description: "Reytingda ishlatiladigan umumlashgan ko'rsatkich komponentlari" },
  { key: 'formula', label: 'Formula va misol', icon: <Calculator />, title: 'Formula va misol', description: 'Joriy (saqlanmagan) qiymatlar bilan hisob qanday ishlashi' },
];

const TAB_FIELD: Partial<Record<TabKey, SettingsProblem['field']>> = { severity: 'severity', limits: 'limits', weights: 'weights', quality: 'quality' };

export default function SettingsPage() {
  // ?tab=weights — konstruktordagi «Sozlamalar» havolasi shu bo'limni ochadi
  return (
    <Suspense fallback={<PageSkeleton />}>
      <SettingsView />
    </Suspense>
  );
}

function SettingsView() {
  const params = useSearchParams();
  const paramTab = params.get('tab') as TabKey | null;
  const stored = useDb((s) => s.settings);
  const templates = useTemplates();
  const [s, setS] = useState<ScoringSettings>(() => structuredClone(stored));
  const [base, setBase] = useState(stored);
  if (base !== stored) {
    setBase(stored);
    setS(structuredClone(stored));
  }
  const [busy, setBusy] = useState(false);
  const [tab, setTab] = useState<TabKey>(paramTab && TABS.some((t) => t.key === paramTab) ? paramTab : 'severity');
  const dirty = JSON.stringify(s) !== JSON.stringify(stored);
  const { dialog: leaveDialog } = useUnsavedChangesGuard(dirty);
  const codes = Array.from(new Set(templates.filter((t) => t.status === 'published').map((t) => t.code))).sort((a, b) => a.localeCompare(b, 'uz', { numeric: true }));
  const weightSum = codes.reduce((a, c) => a + templateWeight(s, c), 0);
  const qiSum = s.qualityIndex.completeness + s.qualityIndex.consistency + s.qualityIndex.timeliness;
  // manfiy qiymat kiritilmaydi (0 ga tenglanadi)
  const num = nonNegative;
  const problems = settingsProblems(s, codes);
  const active = TABS.find((t) => t.key === tab)!;

  // jonli misol: 1 qoida bo'yicha 2 ta xato, 1 qoida bo'yicha 3 ta ogohlantirish, 4 ta bo'sh katak, 1 marta qaytarish, 5 kun kechikish
  const exErr = Math.min(2 * s.severity.error.penalty, s.perRuleCap);
  const exWarn = Math.min(3 * s.severity.warning.penalty, s.perRuleCap);
  const exEmpty = Math.min(4 * s.emptyRequiredCell.penalty, s.emptyRequiredCell.cap);
  const exTemplate = Math.max(0, s.base - exErr - exWarn - exEmpty);
  const exLate = Math.min(Math.max(0, 5 - s.late.graceDays) * s.late.perDay, s.late.cap);
  const exReturn = s.returnedForRevision.penalty;
  const exTotal = Math.max(0, exTemplate - exLate - exReturn);

  return (
    <div className="space-y-6">
      <PageHeader
        title={active.title}
        description={active.description}
        className="mb-0"
        actions={
          <>
            {dirty && (
              <span className="inline-flex h-[22px] items-center gap-1.5 rounded-full bg-[var(--tone-amber-bg)] px-2 text-[12px] font-medium text-[var(--tone-amber-fg)]">
                <span className="size-1.5 rounded-full bg-[#f4b342]" /> Saqlanmagan o&apos;zgarishlar
              </span>
            )}
            <Button variant="outline" onClick={() => setS(structuredClone(stored))} disabled={!dirty || busy}>
              Bekor qilish
            </Button>
            <Button
              disabled={!dirty || busy || problems.length > 0}
              title={problems.length ? problems.map((p) => p.message).join('\n') : undefined}
              onClick={async () => {
                if (settingsProblems(s, codes).length) return;
                setBusy(true);
                await settingsApi.update(s);
                setBusy(false);
                toast.success("Saqlandi — keyingi hisobot yuborishlarga qo'llanadi");
              }}
            >
              {busy ? <Loader2 className="animate-spin" /> : <Save />} Saqlash
            </Button>
          </>
        }
      />

      {dirty && problems.length > 0 && (
        <div role="alert" className="flex gap-2.5 rounded-2xl border border-[var(--tone-rose-bg)] bg-[var(--tone-rose-bg)] px-4 py-3 text-[13.5px] text-[var(--tone-rose-fg)]">
          <AlertCircle className="mt-0.5 size-4 shrink-0" />
          <div className="min-w-0">
            <div className="font-medium">Saqlab bo&apos;lmaydi — quyidagilarni tuzating:</div>
            <ul className="mt-1 list-disc space-y-0.5 pl-4">
              {problems.map((p) => (
                <li key={p.message}>
                  <button type="button" className="text-left underline-offset-2 hover:underline" onClick={() => setTab(p.field)}>
                    {p.message}
                  </button>
                </li>
              ))}
            </ul>
          </div>
        </div>
      )}

      <Callout tone="warning" title="O'zgarishlar faqat keyingi hisobot yuborishlarga ta'sir qiladi">
        Joriy va yopilgan hisobot yuborishlar yuborilgan paytdagi sozlamalar bilan baholanadi · oxirgi saqlash: {fmtDateTime(stored.updatedAt)}
      </Callout>

      <div className="min-w-0 overflow-hidden rounded-2xl border bg-card shadow-[var(--shadow-card)] md:grid md:grid-cols-[220px_minmax(0,1fr)] lg:grid-cols-[240px_minmax(0,1fr)]">
        {/* chap: vertikal bo'limlar ro'yxati (mobil — gorizontal aylantiriladi) */}
        <nav className="flex flex-col border-b md:border-r md:border-b-0" aria-label="Sozlamalar bo'limlari">
          <div className="flex gap-1 overflow-x-auto p-3 [scrollbar-width:none] md:flex-col md:overflow-visible md:p-4" role="tablist" aria-orientation="vertical">
            {TABS.map((t) => (
              <button
                key={t.key}
                type="button"
                role="tab"
                aria-selected={tab === t.key}
                onClick={() => setTab(t.key)}
                className={cn(
                  'flex h-10 shrink-0 items-center gap-2.5 rounded-[10px] border px-3 text-left text-[14px] whitespace-nowrap transition-colors [&_svg]:size-4 [&_svg]:shrink-0',
                  tab === t.key ? 'border-border bg-secondary font-semibold text-foreground [&_svg]:text-[var(--color-primary-hex)]' : 'border-transparent text-muted-foreground hover:bg-secondary/60 hover:text-foreground [&_svg]:text-[var(--color-text-faint)]',
                )}
              >
                {t.icon}
                {t.label}
                {TAB_FIELD[t.key] && problems.some((p) => p.field === TAB_FIELD[t.key]) && <span className="ml-auto size-2 shrink-0 rounded-full bg-[var(--tone-rose-fg)]" aria-label="Xato bor" />}
              </button>
            ))}
          </div>
          {/* jonli natija — har qanday bo'limda ko'rinadi */}
          <div className="mx-4 mt-auto mb-4 hidden rounded-xl border bg-[var(--color-subtle)] p-3.5 md:block">
            <div className="mono-label">Misol: yakuniy ball</div>
            <div className="mt-1 flex items-baseline gap-1.5">
              <span className="text-[28px] leading-none font-semibold tracking-[-0.02em] tabular">{fmtNum(exTotal, 1)}</span>
              <span className="text-[13px] text-muted-foreground">/ {s.base}</span>
            </div>
            <p className="mt-1.5 text-[12px] leading-4 text-muted-foreground">2 xato, 3 ogohlantirish, 4 bo&apos;sh katak, 1 qaytarish, 5 kun kechikish</p>
            <button type="button" onClick={() => setTab('formula')} className="mt-2 text-[12.5px] font-medium text-[var(--color-primary-hex)] hover:underline">
              Hisobni ko&apos;rish
            </button>
          </div>
        </nav>

        {/* o'ng: bo'lim qatorlari */}
        <div className="min-w-0 divide-y" role="tabpanel">
          {tab === 'severity' && (
            <SettingRow title="Standart ayirmalar" description="Topilma jiddiyligi bo'yicha ayiriladigan ball. Bloklovchi va ma'lumot darajalari ball ayirmaydi.">
              <ul className="divide-y rounded-xl border">
                {(['block', 'error', 'warning', 'info'] as Severity[]).map((sev) => {
                  const locked = sev === 'block' || sev === 'info';
                  return (
                    <li key={sev} className="flex flex-wrap items-center gap-3 px-4 py-3">
                      <div className="min-w-0 flex-1 basis-40">
                        <SeverityBadge severity={sev} />
                        <p className="mt-1 text-[12.5px] text-muted-foreground">{SEV_HINT[sev]}</p>
                      </div>
                      <div className="relative">
                        <span className="pointer-events-none absolute top-1/2 left-3 -translate-y-1/2 text-sm text-muted-foreground">−</span>
                        <Input
                          type="number"
                          min={0}
                          className="w-28 pl-7 text-right tabular"
                          disabled={locked}
                          value={s.severity[sev].penalty}
                          onChange={(e) => setS({ ...s, severity: { ...s.severity, [sev]: { ...s.severity[sev], penalty: num(e.target.value) } } })}
                          aria-label={`${sev} ayirmasi`}
                        />
                      </div>
                    </li>
                  );
                })}
              </ul>
            </SettingRow>
          )}

          {tab === 'limits' && (
            <>
              <SettingRow title="Qoida va kataklar" description="Bitta qoida bo'yicha ayirmaning yuqori chegarasi va bo'sh majburiy kataklar uchun jarima." icon={<ShieldAlert />}>
                <div className="grid gap-4 sm:grid-cols-3">
                  <NumField label="Bir qoida bo'yicha maks." value={s.perRuleCap} onChange={(v) => setS({ ...s, perRuleCap: v })} />
                  <NumField label="Bo'sh katak (har biri)" value={s.emptyRequiredCell.penalty} onChange={(v) => setS({ ...s, emptyRequiredCell: { ...s.emptyRequiredCell, penalty: v } })} />
                  <NumField label="Bo'sh kataklar — maks." value={s.emptyRequiredCell.cap} onChange={(v) => setS({ ...s, emptyRequiredCell: { ...s.emptyRequiredCell, cap: v } })} />
                </div>
              </SettingRow>
              <SettingRow title="Kechikish" description="Muddatdan kechikkan har bir kun uchun jarima; imtiyozli kunlar hisobga olinmaydi." icon={<Clock />}>
                <div className="grid gap-4 sm:grid-cols-3">
                  <NumField label="Kuniga" value={s.late.perDay} onChange={(v) => setS({ ...s, late: { ...s.late, perDay: v } })} />
                  <NumField label="Maksimum" value={s.late.cap} onChange={(v) => setS({ ...s, late: { ...s.late, cap: v } })} />
                  <NumField label="Imtiyoz (kun)" value={s.late.graceDays} onChange={(v) => setS({ ...s, late: { ...s.late, graceDays: v } })} />
                </div>
              </SettingRow>
              <SettingRow title="Qaytarish" description="Hisobot tuzatish uchun qaytarilgan har bir holat uchun hisobot yuborish balidan ayiriladi.">
                <div className="grid gap-4 sm:grid-cols-3">
                  <NumField label="Har bir qaytarish" value={s.returnedForRevision.penalty} onChange={(v) => setS({ ...s, returnedForRevision: { penalty: v } })} />
                </div>
              </SettingRow>
            </>
          )}

          {tab === 'weights' && (
            <SettingRow
              title="Vaznlar"
              description={`Har bir shaklning AKM yakuniy balidagi ulushi — yagona manba (konstruktorda faqat ko'rsatiladi). Belgilanmagan shakl vazni ${DEFAULT_TEMPLATE_WEIGHT}. Yig'indi 100 bo'lishi tavsiya etiladi.`}
              aside={
                <span className={cn('inline-flex h-[22px] items-center rounded-full px-2 text-[12px] font-semibold tabular', weightSum === 100 ? 'bg-[var(--tone-green-bg)] text-[var(--tone-green-fg)]' : 'bg-[var(--tone-amber-bg)] text-[var(--tone-amber-fg)]')}>
                  Jami: {weightSum}
                </span>
              }
            >
              <div className="mb-4 flex h-2.5 gap-0.5 overflow-hidden rounded-full bg-[var(--chart-grid)]" aria-hidden>
                {codes.map((c, i) => (
                  <div key={c} className={cn('h-full first:rounded-l-full last:rounded-r-full', WEIGHT_COLORS[i % WEIGHT_COLORS.length])} style={{ width: `${(templateWeight(s, c) / Math.max(1, weightSum)) * 100}%` }} title={`${c}: ${templateWeight(s, c)}`} />
                ))}
              </div>
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 2xl:grid-cols-4">
                {codes.map((c, i) => (
                  <label key={c} className="space-y-1.5 rounded-xl border p-3 transition-colors focus-within:border-[var(--color-primary-ghost)]">
                    <span className="flex items-center gap-1.5">
                      <span className={cn('size-2 rounded-full', WEIGHT_COLORS[i % WEIGHT_COLORS.length])} />
                      <span className="font-mono text-[13px] font-semibold">{c}</span>
                      <span className="ml-auto text-[12px] text-muted-foreground tabular">{weightSum ? `${fmtNum((templateWeight(s, c) / weightSum) * 100, 0)}%` : ''}</span>
                    </span>
                    <Input type="number" min={0} className="tabular" value={s.templateWeights[c] ?? ''} placeholder={String(DEFAULT_TEMPLATE_WEIGHT)} onChange={(e) => setS({ ...s, templateWeights: { ...s.templateWeights, [c]: num(e.target.value) } })} />
                  </label>
                ))}
              </div>
              {weightSum !== 100 && <p className="mt-3 text-[12.5px] text-[var(--tone-amber-fg)]">Vaznlar yig&apos;indisi 100 bo&apos;lishi tavsiya etiladi (hozir {weightSum}).</p>}
            </SettingRow>
          )}

          {tab === 'quality' && (
            <SettingRow
              title="Komponentlar ulushi"
              description="Sifat indeksi = to'liqlik, muvofiqlik va o'z vaqtidalik komponentlarining vaznli yig'indisi. Yig'indi 1 bo'lishi kerak."
              aside={
                <span className={cn('inline-flex h-[22px] items-center rounded-full px-2 text-[12px] font-semibold tabular', Math.abs(qiSum - 1) <= 0.001 ? 'bg-[var(--tone-green-bg)] text-[var(--tone-green-fg)]' : 'bg-[var(--tone-amber-bg)] text-[var(--tone-amber-fg)]')}>
                  Jami: {qiSum.toFixed(2)}
                </span>
              }
            >
              <div className="space-y-3">
                {(
                  [
                    ['completeness', "To'liqlik", "Majburiy kataklar to'ldirilganligi, %"],
                    ['consistency', 'Muvofiqlik (ball)', 'Tekshiruv bali'],
                    ['timeliness', "O'z vaqtida", 'Muddatda yuborilgan ulush, %'],
                  ] as const
                ).map(([k, l, d]) => (
                  <label key={k} className="flex flex-wrap items-center gap-x-4 gap-y-2 rounded-xl border p-3.5">
                    <span className="min-w-0 flex-1 basis-44">
                      <span className="block text-[14px] font-medium">{l}</span>
                      <span className="block text-[12.5px] text-muted-foreground">{d}</span>
                      <span className="mt-2 block h-2 overflow-hidden rounded-full bg-[var(--chart-grid)]">
                        <span className="block h-full rounded-full bg-[var(--brand)] transition-[width]" style={{ width: `${Math.min(1, s.qualityIndex[k]) * 100}%` }} />
                      </span>
                    </span>
                    <Input type="number" step="0.05" min={0} max={1} className="w-28 text-right tabular" value={s.qualityIndex[k]} aria-invalid={Math.abs(qiSum - 1) > 0.001} onChange={(e) => setS({ ...s, qualityIndex: { ...s.qualityIndex, [k]: Math.min(1, num(e.target.value)) } })} />
                  </label>
                ))}
              </div>
            </SettingRow>
          )}

          {tab === 'formula' && (
            <>
              <SettingRow title="Formula" description="Ajratilgan qiymatlar — joriy (saqlanmagan) sozlamalar.">
                <div className="space-y-3 text-[13px]">
                  <FormulaBlock title="Shakl bali">
                    {s.base} − Σ min(qoida ayirmasi, <V>{s.perRuleCap}</V>) − min(bo&apos;sh katak × <V>{s.emptyRequiredCell.penalty}</V>, <V>{s.emptyRequiredCell.cap}</V>)
                  </FormulaBlock>
                  <FormulaBlock title="Hisobot yuborish bo'yicha AKM bali">
                    Σ(shakl bali × vazn) / Σ vazn − kechikish − qaytarish × <V>{s.returnedForRevision.penalty}</V>
                  </FormulaBlock>
                  <FormulaBlock title="Kechikish">
                    min(max(0, kun − <V>{s.late.graceDays}</V>) × <V>{s.late.perDay}</V>, <V>{s.late.cap}</V>)
                  </FormulaBlock>
                  <FormulaBlock title="Sifat indeksi">
                    <V>{s.qualityIndex.completeness}</V> × to&apos;liqlik + <V>{s.qualityIndex.consistency}</V> × muvofiqlik + <V>{s.qualityIndex.timeliness}</V> × o&apos;z vaqtida
                  </FormulaBlock>
                </div>
              </SettingRow>
              <SettingRow title="Misol hisob" description="Bitta shakl misolida: 2 xato, 3 ogohlantirish, 4 bo'sh katak, 1 qaytarish, 5 kun kechikish. Asoslangan ogohlantirish qabul qilinsa, uning ayirmasi qaytariladi.">
                <div className="overflow-hidden rounded-xl border">
                  <ul className="space-y-2 p-4 text-[13.5px]">
                    <ExRow k="Boshlang'ich" v={s.base} />
                    <ExRow k={`Xatolar (2 × ${s.severity.error.penalty})`} v={-exErr} />
                    <ExRow k={`Ogohlantirishlar (3 × ${s.severity.warning.penalty})`} v={-exWarn} />
                    <ExRow k={`Bo'sh kataklar (4 × ${s.emptyRequiredCell.penalty})`} v={-exEmpty} />
                    <ExRow k="Shakl bali" v={exTemplate} strong />
                    <ExRow k="Kechikish (5 kun)" v={-exLate} />
                    <ExRow k="Qaytarish (1 marta)" v={-exReturn} />
                  </ul>
                  <div className="flex items-center justify-between border-t bg-[var(--color-primary-soft)] px-4 py-3">
                    <span className="text-[14px] font-medium">Yakuniy ball</span>
                    <span className="text-[24px] leading-none font-semibold tracking-[-0.02em] text-[var(--color-primary-hex)] tabular">{fmtNum(exTotal, 1)}</span>
                  </div>
                </div>
              </SettingRow>
            </>
          )}
        </div>
      </div>
      {leaveDialog}
    </div>
  );
}

/** Trendora sozlamalar qatori: chapda sarlavha + izoh, o'ngda boshqaruv elementlari */
function SettingRow({ title, description, icon, aside, children }: { title: string; description?: string; icon?: ReactNode; aside?: ReactNode; children: ReactNode }) {
  return (
    <section className="grid gap-4 p-5 md:p-6 xl:grid-cols-[minmax(0,280px)_minmax(0,1fr)] xl:gap-10">
      <div className="min-w-0">
        <h2 className="flex flex-wrap items-center gap-2 text-[16px] leading-6 font-semibold tracking-[-0.01em]">
          {icon && <span className="text-[var(--color-text-faint)] [&_svg]:size-4">{icon}</span>}
          {title}
          {aside}
        </h2>
        {description && <p className="mt-1 text-[13.5px] leading-5 text-muted-foreground">{description}</p>}
      </div>
      <div className="min-w-0">{children}</div>
    </section>
  );
}

function NumField({ label, value, onChange }: { label: string; value: number; onChange: (v: number) => void }) {
  return (
    <div className="min-w-0 space-y-1.5">
      <Label className="text-[13px] font-medium">{label}</Label>
      <Input type="number" min={0} className="tabular" value={value} onChange={(e) => onChange(nonNegative(e.target.value))} />
    </div>
  );
}

function FormulaBlock({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="rounded-xl border bg-[var(--color-subtle)] px-4 py-3">
      <div className="mono-label mb-1">{title}</div>
      <div className="font-mono leading-relaxed break-words">{children}</div>
    </div>
  );
}

function V({ children }: { children: ReactNode }) {
  return <b className="rounded-[5px] bg-[var(--color-primary-soft)] px-1 font-semibold text-[var(--color-primary-hex)] tabular">{children}</b>;
}

function ExRow({ k, v, strong }: { k: string; v: number; strong?: boolean }) {
  return (
    <li className={cn('flex items-center justify-between gap-3', strong && 'border-t pt-2 font-semibold')}>
      <span className={cn('min-w-0 truncate', !strong && 'text-muted-foreground')}>{k}</span>
      <span className={cn('shrink-0 tabular', v < 0 && 'text-[var(--tone-rose-fg)]')}>{v < 0 ? `−${fmtNum(-v, 0)}` : fmtNum(v, v % 1 ? 1 : 0)}</span>
    </li>
  );
}
