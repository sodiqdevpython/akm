'use client';

import { useMemo, useState } from 'react';
import { Check, CheckCircle2, ChevronDown, ChevronRight, Crosshair, MessageSquareText, ShieldOff, Wand2, X } from 'lucide-react';
import type { Finding, Justification, Severity } from '@/types';
import { justificationState, type FindingImpact, type JustificationState, type ScoreImpacts } from '@/lib/scoring';
import { cn } from '@/lib/utils';
import { Button } from '@/components/ui/button';
import { Textarea } from '@/components/ui/textarea';
import { SEVERITY_ORDER, SeverityBadge, SeverityIcon } from '@/components/common/badges';
import { formatValue, stripTemplate, type TemplateModel } from '@/lib/validation';
import { useT } from '@/lib/i18n/react';
import { useValidationEnabled } from '@/services/useValidationEnabled';

interface Props {
  findings: Finding[];
  model: TemplateModel;
  justifications: Justification[];
  mode: 'akm' | 'manager' | 'readonly';
  onGoTo?: (f: Finding) => void;
  onJustify?: (f: Finding, text: string) => Promise<void> | void;
  onFix?: (f: Finding) => void;
  /** avto-tuzatish faqat tahrirlanadigan hisobotda */
  canFix?: boolean;
  onDecide?: (j: Justification, accept: boolean, note?: string) => void;
  /** ballga haqiqiy ta'sir (cheklovlar bilan) — berilsa sarlavha va topilma ayirmalari shundan olinadi */
  impacts?: ScoreImpacts | null;
  className?: string;
}

const SEV_LABEL: Record<Severity, string> = {
  block: 'Bloklovchi xatolar',
  error: 'Xatolar',
  warning: 'Ogohlantirishlar',
  info: "Ma'lumot uchun",
};

export function FindingsPanel({ findings, model, justifications, mode, onGoTo, onJustify, onFix, onDecide, canFix = true, impacts, className }: Props) {
  const validationOn = useValidationEnabled();
  const [open, setOpen] = useState<Record<Severity, boolean>>({ block: true, error: true, warning: true, info: false });
  const groups = useMemo(() => {
    const g: Record<Severity, Finding[]> = { block: [], error: [], warning: [], info: [] };
    for (const f of findings) g[f.severity].push(f);
    return g;
  }, [findings]);
  const jByKey = useMemo(() => new Map(justifications.map((j) => [j.findingKey, j])), [justifications]);

  if (!findings.length && !validationOn) {
    return (
      <div className={cn('flex flex-col items-center gap-2 px-4 py-12 text-center', className)}>
        <span className="mb-1 flex size-12 items-center justify-center rounded-full bg-[var(--tone-amber-bg)] text-[var(--tone-amber-fg)]">
          <ShieldOff className="size-5" />
        </span>
        <div className="text-[15px] font-semibold">Jadval tekshiruvi vaqtincha o&apos;chirilgan</div>
        <div className="text-[13px] text-muted-foreground">Administrator qaroriga ko&apos;ra xatolar tekshirilmaydi — qiymatlar saqlanadi va yuboriladi</div>
      </div>
    );
  }

  if (!findings.length) {
    return (
      <div className={cn('flex flex-col items-center gap-2 px-4 py-12 text-center', className)}>
        <span className="mb-1 flex size-12 items-center justify-center rounded-full bg-[var(--tone-green-bg)] text-[var(--tone-green-fg)] shadow-[0_0_0_6px_color-mix(in_oklab,var(--tone-green-bg),transparent_40%)]">
          <CheckCircle2 className="size-5" />
        </span>
        <div className="text-[15px] font-semibold">Topilma yo&apos;q</div>
        <div className="text-[13px] text-muted-foreground">Barcha tekshiruv qoidalari bajarildi</div>
      </div>
    );
  }

  return (
    <div className={cn('divide-y', className)}>
      {SEVERITY_ORDER.filter((s) => groups[s].length).map((sev) => (
        <div key={sev}>
          <button
            className="flex w-full items-center gap-2 px-4 py-3 text-left text-[13px] font-semibold transition-colors duration-150 outline-none hover:bg-[var(--color-subtle)] focus-visible:bg-[var(--color-subtle)]"
            onClick={() => setOpen((o) => ({ ...o, [sev]: !o[sev] }))}
            aria-expanded={open[sev]}
          >
            {open[sev] ? <ChevronDown className="size-4 text-muted-foreground" /> : <ChevronRight className="size-4 text-muted-foreground" />}
            <span className="flex-1">{SEV_LABEL[sev]}</span>
            {(() => {
              // ballga haqiqiy ta'sir: qoida bo'yicha maks −perRuleCap, bo'sh majburiy kataklar — maks cap
              const total = impacts
                ? impacts.bySeverity[sev]
                : groups[sev].filter((f) => justificationState(jByKey.get(f.key), f) !== 'accepted').reduce((s, f) => s + f.penalty, 0);
              return mode !== 'akm' && total > 0 ? (
                <span className="text-[12px] font-medium text-[var(--tone-rose-fg)] tabular" title="Ballga haqiqiy ta'sir (qoida bo'yicha cheklovlar hisobga olingan)">
                  −{total}
                </span>
              ) : null;
            })()}
            <SeverityBadge severity={sev} count={groups[sev].length} />
          </button>
          {open[sev] && (
            <ul className="space-y-2 px-3 pb-3">
              {groups[sev].map((f) => (
                <FindingItem
                  key={f.key}
                  f={f}
                  model={model}
                  j={jByKey.get(f.key)}
                  impact={impacts?.byKey.get(f.key)}
                  mode={mode}
                  onGoTo={onGoTo}
                  onJustify={onJustify}
                  onFix={canFix ? onFix : undefined}
                  onDecide={onDecide}
                />
              ))}
            </ul>
          )}
        </div>
      ))}
    </div>
  );
}

const J_LABEL: Record<JustificationState, string> = {
  accepted: 'Izoh qabul qilindi — ball qaytarildi',
  rejected: 'Izoh rad etildi',
  pending: "Izoh — boshqaruvchi ko'rib chiqadi",
  stale: "Izoh eskirgan — qiymat o'zgardi",
};

function FindingItem({ f, model, j, impact, mode, onGoTo, onJustify, onFix, onDecide }: { f: Finding; model: TemplateModel; j?: Justification; impact?: FindingImpact } & Omit<Props, 'findings' | 'model' | 'justifications' | 'impacts'>) {
  const t = useT();
  const [justifying, setJustifying] = useState(false);
  const [text, setText] = useState(j?.text ?? '');
  const [note, setNote] = useState('');
  const formWide = f.where === '*';
  const [rowCode, colPath] = f.where.split('/');
  const row = formWide ? undefined : model.rowByCode.get(rowCode);
  const col = colPath ? model.columnByPath.get(colPath) : undefined;
  // shakl darajasidagi topilmada (bo'sh / kam to'ldirilgan) son qiymatlari xabarning o'zida
  const hasNumbers = !formWide && (f.actual !== null || f.expected !== null);
  // matnli topilma (masalan havola formati): kutilgan qiymat va farq yo'q — faqat kiritilgan qiymat to'liq ko'rsatiladi
  const actualOnly = hasNumbers && f.expected === null && f.diff === null;
  const jState = justificationState(j, f);
  const penalty = impact ? impact.penalty : f.penalty;

  return (
    <li
      className={cn(
        'rounded-xl border bg-card p-3 text-[12.5px] shadow-[var(--shadow-xs)]',
        f.severity === 'block' && 'border-[color-mix(in_oklab,var(--tone-rose-fg),transparent_60%)]',
        jState === 'accepted' && 'border-[color-mix(in_oklab,var(--tone-sky-fg),transparent_65%)] bg-[var(--tone-sky-bg)]',
      )}
    >
      <div className="flex items-start gap-2">
        <SeverityIcon severity={f.severity} className="mt-0.5" />
        <div className="min-w-0 flex-1">
          <div className="leading-snug font-medium">{f.message}</div>
          <div className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-0.5 text-[11.5px] text-muted-foreground">
            <span className="font-mono">{f.ruleId}</span>
            <span className="truncate">
              {formWide ? 'Butun shakl' : row ? `${row.code}. ${row.node.label}` : rowCode}
              {col && ` › ${col.labels.join(' › ')}`}
            </span>
            {mode !== 'akm' && penalty > 0 && (
              <span
                className={cn('font-medium', jState === 'accepted' ? 'text-[var(--tone-sky-fg)] line-through' : 'text-[var(--tone-rose-fg)]')}
                title={impact?.capped ? `Bu qoida bo'yicha jami ayirma ${impact.cap} ball bilan cheklangan — ballda −${impact.ruleTotal}` : undefined}
              >
                −{penalty} ball
                {impact?.capped && <span className="font-normal text-muted-foreground"> · qoida bo&apos;yicha maks −{impact.cap}</span>}
              </span>
            )}
          </div>
          {actualOnly && (
            <div className="mt-2 rounded-[10px] bg-secondary px-2.5 py-1.5 text-[11.5px]">
              <span className="text-muted-foreground">Kiritilgan: </span>
              <span className="font-medium break-all">{formatValue(f.actual) || '—'}</span>
            </div>
          )}
          {hasNumbers && !actualOnly && (
            <div className="mt-2 grid grid-cols-3 gap-2 rounded-[10px] bg-secondary px-2.5 py-1.5 text-[11.5px]">
              <div>
                <div className="text-muted-foreground">Kutilgan</div>
                <div className="font-medium tabular">{formatValue(f.expected) || '—'}</div>
              </div>
              <div>
                <div className="text-muted-foreground">Kiritilgan</div>
                <div className="truncate font-medium tabular" title={String(formatValue(f.actual))}>
                  {formatValue(f.actual) || '—'}
                </div>
              </div>
              <div>
                <div className="text-muted-foreground">Farq</div>
                <div className={cn('font-medium tabular', f.diff ? 'text-[var(--tone-rose-fg)]' : '')}>{f.diff !== null ? `${f.diff > 0 ? '+' : ''}${formatValue(f.diff)}` : '—'}</div>
              </div>
            </div>
          )}
          {j && jState && (
            <div
              className={cn(
                'mt-2 rounded-[8px] border-l-[3px] px-2.5 py-1.5',
                jState === 'accepted'
                  ? 'border-l-[var(--tone-sky-fg)] bg-[var(--tone-sky-bg)]'
                  : jState === 'rejected'
                    ? 'border-l-[var(--color-error)] bg-[var(--tone-rose-bg)]'
                    : jState === 'stale'
                      ? 'border-l-[var(--color-error)] bg-[var(--tone-amber-bg)]'
                      : 'border-l-[var(--series-3)] bg-[var(--tone-amber-bg)]',
              )}
            >
              <div className="text-[10.5px] font-semibold tracking-[0.02em] uppercase opacity-90">{mode === 'akm' && jState === 'accepted' ? 'Izoh qabul qilindi' : J_LABEL[jState]}</div>
              <div className={cn('text-[11px]', jState === 'stale' && 'text-muted-foreground line-through')}>{j.text}</div>
              {jState === 'stale' && (
                <div className="mt-0.5 text-[11px] font-medium text-[var(--tone-amber-fg)]">
                  {mode === 'manager'
                    ? "Izoh boshqa qiymat uchun yozilgan — qabul qilib bo'lmaydi."
                    : j.status === 'accepted'
                      ? "Izoh yozilgandan keyin qiymat o'zgardi. Joriy qiymat uchun qayta asoslang."
                      : "Izoh yozilgandan keyin qiymat o'zgardi — joriy qiymat uchun qayta asoslang."}
                </div>
              )}
              {j.decisionNote && <div className="text-[11px] text-muted-foreground">Javob: {j.decisionNote}</div>}
            </div>
          )}
          <div className="mt-2 flex flex-wrap gap-1.5">
            {onGoTo && f.where && (!formWide || f.cells.length > 0) && (
              <Button size="xs" variant="ghost" onClick={() => onGoTo(f)}>
                <Crosshair /> Katakka o&apos;tish
              </Button>
            )}
            {mode === 'akm' && f.autoFix && onFix && (
              <Button size="xs" variant="outline" onClick={() => onFix(f)}>
                <Wand2 /> {f.autoFix.label}
              </Button>
            )}
            {mode === 'akm' && f.severity === 'warning' && onJustify && jState !== 'accepted' && (
              <Button size="xs" variant="outline" onClick={() => setJustifying((v) => !v)}>
                <MessageSquareText /> {jState === 'stale' ? 'Qayta asoslash' : j ? 'Izohni tahrirlash' : 'Izoh bilan asoslash'}
              </Button>
            )}
            {mode === 'manager' && j?.status === 'pending' && onDecide && (
              <>
                <Button
                  size="xs"
                  variant="outline"
                  className="text-[var(--tone-green-fg)]"
                  disabled={jState === 'stale'}
                  title={jState === 'stale' ? "Izoh eski qiymat uchun yozilgan" : undefined}
                  onClick={() => onDecide(j, true)}
                >
                  <Check /> Qabul qilish → ball qaytariladi
                </Button>
                <Button size="xs" variant="outline" className="text-[var(--tone-rose-fg)]" onClick={() => onDecide(j, false, note || undefined)}>
                  <X /> Rad etish
                </Button>
              </>
            )}
          </div>
          {mode === 'manager' && j?.status === 'pending' && (
            <input className="mt-2 h-8 w-full rounded-[8px] border border-input bg-card px-2.5 text-[12px] shadow-[var(--shadow-xs)] outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/15" placeholder="Rad etish sababi (ixtiyoriy)" value={note} onChange={(e) => setNote(e.target.value)} />
          )}
          {justifying && (
            <div className="mt-2 space-y-1.5">
              <Textarea autoFocus value={text} onChange={(e) => setText(e.target.value)} placeholder="Nega bu qiymat to'g'ri? Masalan: fond xatlovdan so'ng hisobdan chiqarildi (dalolatnoma №…)" className="min-h-20 text-[12.5px]" />
              <div className={cn('text-[11px]', text.trim().length < 5 ? 'text-[var(--color-text-faint)]' : 'text-[var(--tone-green-fg)]')}>Boshqaruvchi ko&apos;rib chiqadi · kamida 5 ta belgi</div>
              <div className="flex items-center justify-end gap-1.5">
                <Button size="xs" variant="ghost" onClick={() => setJustifying(false)}>
                  {t('common.cancel')}
                </Button>
                <Button
                  size="xs"
                  disabled={text.trim().length < 5}
                  onClick={async () => {
                    await onJustify?.(f, text.trim());
                    setJustifying(false);
                  }}
                >
                  Izohni saqlash
                </Button>
              </div>
            </div>
          )}
        </div>
      </div>
    </li>
  );
}

export function findingCells(f: Finding): string[] {
  return f.cells.map(stripTemplate);
}
