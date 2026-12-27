'use client';

// Pasport (viloyat, tuman yoki AKM): yuqorida asosiy ko'rsatkichlar, ostida bloklar — katta raqamlar, to'liq kenglik.
// Tahrir rejimida shu kataklarning o'zi kiritish maydoniga aylanadi; hisoblanadigan maydonlar tahrirlanmaydi.

import type { ReactNode } from 'react';
import { BookOpen, Building2, CalendarDays, HandHelping, Laptop, PencilLine, Save, UsersRound, Wallet, Wifi, X } from 'lucide-react';
import { cn } from '@/lib/utils';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { IconTile } from '@/components/common/visual';
import type { Tone } from '@/components/common/badges';
import { fmtDateTime } from '@/lib/format';
import { fmtValue, isYesNo, showValue, toText } from '@/lib/passport';
import type { Passport, PassportField, PassportKind } from '@/services/passports';
import type { PassportEditor } from './usePassport';

const ICONS: Record<string, { icon: ReactNode; tone: Tone }> = {
  building: { icon: <Building2 />, tone: 'blue' },
  equipment: { icon: <Laptop />, tone: 'violet' },
  fund: { icon: <BookOpen />, tone: 'green' },
  staff: { icon: <UsersRound />, tone: 'amber' },
  service: { icon: <HandHelping />, tone: 'sky' },
  digital: { icon: <Wifi />, tone: 'violet' },
  events: { icon: <CalendarDays />, tone: 'rose' },
  finance: { icon: <Wallet />, tone: 'green' },
};

/** Yig'indi hamma AKMni qamramagan bo'lsa — nechta AKM ma'lumotidan chiqqani (raqam to'liq deb tushunilmasin) */
function partial(field: PassportField, kind: PassportKind): string | null {
  if (kind === 'organization' || field.value === null || field.source === 'manual' || field.source === 'registry') return null;
  return field.filled < field.total ? `${field.filled} / ${field.total} AKM ma'lumoti` : null;
}

function hint(field: PassportField): string | undefined {
  if (field.formula) return field.formula;
  if (field.source === 'manual') return field.auto === null ? "Qo'lda kiritilgan" : `Qo'lda kiritilgan (avtomatik: ${showValue({ ...field, value: field.auto })})`;
  return undefined;
}

function FieldInput({ field, kind, editor, large }: { field: PassportField; kind: PassportKind; editor: PassportEditor; large?: boolean }) {
  const text = editor.draft[field.key] ?? toText(field.value);
  const error = editor.errors[field.key];
  if (isYesNo(field, kind))
    return (
      <div className="inline-flex h-10 shrink-0 items-center rounded-[10px] border bg-secondary p-1" role="group" aria-label={field.label}>
        {(
          [
            ['ha', 'Ha'],
            ['yoq', "Yo'q"],
          ] as const
        ).map(([v, label]) => (
          <button
            key={v}
            type="button"
            aria-pressed={text === v}
            // qayta bosilsa — tanlov olib tashlanadi
            onClick={() => editor.set(field.key, text === v ? '' : v)}
            className={cn('inline-flex h-full min-w-14 items-center justify-center rounded-[7px] px-3 text-[14px] font-medium transition', text === v ? 'bg-card text-foreground shadow-[var(--shadow-xs)]' : 'text-muted-foreground hover:text-foreground')}
          >
            {label}
          </button>
        ))}
      </div>
    );
  return (
    <div className={cn('min-w-0', large ? 'w-full' : 'w-44 shrink-0')}>
      <Input
        value={text}
        onChange={(e) => editor.set(field.key, e.target.value)}
        onKeyDown={(e) => e.key === 'Enter' && void editor.save()}
        inputMode="decimal"
        autoFocus={editor.focus === field.key}
        aria-label={field.label}
        aria-invalid={Boolean(error)}
        placeholder={field.auto === null ? 'kiritilmagan' : `avto: ${showValue({ ...field, value: field.auto })}`}
        className={cn('font-semibold tabular', large ? 'h-11 text-[17px]' : 'text-right text-[16px]')}
      />
      {error && <div className="mt-1 text-[12.5px] text-[var(--color-error)]">{error}</div>}
    </div>
  );
}

function Value({ field, editor, className, unitClassName, large }: { field: PassportField; editor: PassportEditor; className: string; unitClassName: string; large?: boolean }) {
  if (field.value === null) {
    if (editor.canEdit && field.editable)
      return (
        <button
          type="button"
          onClick={() => editor.start(field.key)}
          aria-label={`${field.label} — kiritish`}
          title="Kiritish"
          className={cn('group/empty relative rounded-lg text-[var(--color-text-faint)] transition hover:text-[var(--color-primary-hex)] focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:outline-none', className)}
        >
          — <PencilLine className={cn('absolute top-1/2 size-4 -translate-y-1/2 opacity-0 transition group-hover/empty:opacity-100 group-focus-visible/empty:opacity-100', large ? 'left-full ml-2' : 'right-full mr-2')} />
        </button>
      );
    return <span className={cn('text-[var(--color-text-faint)]', className)}>—</span>;
  }
  return (
    <span className={cn('tabular', large ? 'inline-flex flex-wrap items-baseline' : 'whitespace-nowrap', className)} title={hint(field)}>
      <span className="whitespace-nowrap">{showValue(field)}</span>
      {field.unit && typeof field.value === 'number' && <span className={cn('ml-1.5 font-medium text-muted-foreground', unitClassName)}>{field.unit}</span>}
    </span>
  );
}

const ManualMark = () => <PencilLine className="ml-1.5 inline size-3.5 align-[-2px] text-[var(--color-text-faint)]" aria-label="qo'lda kiritilgan" />;

function Tile({ field, kind, editor, className }: { field: PassportField; kind: PassportKind; editor: PassportEditor; className?: string }) {
  const note = partial(field, kind);
  return (
    <div className={cn('flex min-w-0 flex-col gap-3 rounded-2xl border bg-card p-5 shadow-[var(--shadow-card)]', className)}>
      <div className="text-[15px] font-medium text-muted-foreground">
        {field.label}
        {field.source === 'manual' && !editor.editing && <ManualMark />}
      </div>
      <div className="min-w-0">
        {editor.editing && field.editable ? (
          <FieldInput field={field} kind={kind} editor={editor} large />
        ) : (
          <Value large field={field} editor={editor} className="text-[30px] leading-tight font-semibold tracking-[-0.03em] 2xl:text-[32px]" unitClassName="text-[14px] tracking-normal" />
        )}
        {note && !editor.editing && <div className="mt-1 text-[13px] text-muted-foreground">{note}</div>}
      </div>
    </div>
  );
}

function Row({ field, kind, editor }: { field: PassportField; kind: PassportKind; editor: PassportEditor }) {
  const note = partial(field, kind);
  return (
    <li className="flex min-h-[60px] flex-1 items-center justify-between gap-4 px-5 py-2.5">
      <span className="min-w-0 text-[15px] leading-snug">
        {field.label}
        {field.source === 'manual' && !editor.editing && <ManualMark />}
        {note && !editor.editing && <span className="block text-[12.5px] text-muted-foreground">{note}</span>}
        {field.formula && <span className="block text-[12.5px] text-muted-foreground">{field.formula}</span>}
      </span>
      {editor.editing && field.editable ? (
        <FieldInput field={field} kind={kind} editor={editor} />
      ) : (
        <Value field={field} editor={editor} className="shrink-0 text-[21px] font-semibold tracking-[-0.02em]" unitClassName="text-[13px] tracking-normal" />
      )}
    </li>
  );
}

export function PassportSheet({ passport, editor }: { passport: Passport; editor: PassportEditor }) {
  const [main, ...blocks] = passport.blocks;
  const area = passport.kind !== 'organization';
  return (
    <div className="space-y-5">
      {main && (
        <section aria-label={main.title} className={cn('grid grid-cols-2 gap-4', area ? 'xl:grid-cols-4 min-[110rem]:grid-cols-7' : 'md:grid-cols-3 min-[110rem]:grid-cols-6')}>
          {main.fields.map((f, i) => (
            // hududda 7 ta plitka: birinchisi ikki ustunni egallaydi — qator to'liq chiqadi (eng keng ekranda — hammasi bir qatorda)
            <Tile key={f.key} field={f} kind={passport.kind} editor={editor} className={area && i === 0 ? 'col-span-2 min-[110rem]:col-span-1' : undefined} />
          ))}
        </section>
      )}
      <div className="grid gap-5 lg:grid-cols-2 min-[110rem]:grid-cols-4">
        {blocks.map((b) => (
          <section key={b.key} aria-label={b.title} className="flex min-w-0 flex-col rounded-2xl border bg-card shadow-[var(--shadow-card)]">
            <h2 className="flex items-center gap-3 border-b px-5 py-4 text-[18px] font-semibold tracking-[-0.01em]">
              <IconTile icon={ICONS[b.key]?.icon} tone={ICONS[b.key]?.tone} /> {b.title}
            </h2>
            {/* yonma-yon kartalarda maydonlar soni har xil — qatorlar cho'zilib, bo'sh joy qolmaydi */}
            <ul className="flex flex-1 flex-col divide-y">
              {b.fields.map((f) => (
                <Row key={f.key} field={f} kind={passport.kind} editor={editor} />
              ))}
            </ul>
          </section>
        ))}
      </div>
      {passport.updatedAt && !editor.editing && (
        <p className="text-[13px] text-muted-foreground">
          Oxirgi tahrir: {fmtDateTime(passport.updatedAt)}
          {passport.updatedBy && ` · ${passport.updatedBy}`}
        </p>
      )}
      {editor.editing && (
        <div className="sticky -bottom-4 z-20 -mx-4 border-t bg-card px-4 py-3 md:-bottom-6 md:-mx-6 md:px-6">
          <div className="flex flex-wrap items-center gap-3">
            <p className="min-w-0 flex-1 basis-60 text-[14px] text-muted-foreground">
              {editor.invalid ? (
                <span className="text-[var(--color-error)]">{editor.invalid} ta maydonda xato bor</span>
              ) : editor.count ? (
                `${fmtValue(editor.count)} ta maydon o'zgardi`
              ) : (
                "Maydon bo'shatilsa, avtomatik qiymatga qaytadi"
              )}
            </p>
            <Button variant="outline" onClick={() => editor.confirmLeave(editor.cancel)} disabled={editor.busy}>
              <X /> Bekor qilish
            </Button>
            <Button onClick={() => void editor.save()} disabled={editor.busy || !editor.count || editor.invalid > 0}>
              <Save /> {editor.busy ? 'Saqlanmoqda…' : 'Saqlash'}
            </Button>
          </div>
        </div>
      )}
    </div>
  );
}
