'use client';

// Trendora amallar qatori uchun: davr chipi (kalendar ikonkali tanlov), "faqat qabul qilinganlar"
// almashtirgichi va "Filtr" popover tugmasi.

import type { ReactNode } from 'react';
import { CalendarDays, Check, ListFilter } from 'lucide-react';
import type { PeriodKey } from '@/types';
import { cn } from '@/lib/utils';
import { Button } from '@/components/ui/button';
import { Popover, PopoverContent, PopoverTrigger } from '@/components/ui/popover';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { Switch } from '@/components/ui/switch';
import { periodTitle } from '@/lib/periods';

/** eski API bilan moslik uchun (`hero`) — yangi uslubda ikkalasi ham bir xil ko'rinadi */
type Variant = 'default' | 'hero';

/** Davr chipi (Trendora "Last updated: …" chipi uslubida) */
export function PeriodPicker({
  periods,
  value,
  onChange,
  provisional,
  className,
}: {
  periods: PeriodKey[];
  value: PeriodKey;
  onChange: (p: PeriodKey) => void;
  /** yakunlanmagan (ochiq e'lon) davrlar — ro'yxatda "dastlabki" deb belgilanadi */
  provisional?: (p: PeriodKey) => boolean;
  variant?: Variant;
  className?: string;
}) {
  return (
    <Select value={value} onValueChange={(v) => onChange(v as PeriodKey)}>
      <SelectTrigger aria-label="Davr" className={cn('h-10 max-w-full min-w-0 gap-2 pl-3 font-medium sm:w-auto sm:min-w-56', className)}>
        <CalendarDays className="size-4! text-muted-foreground" />
        <span className="hidden text-muted-foreground sm:inline">Davr:</span>
        <SelectValue />
      </SelectTrigger>
      <SelectContent>
        {[...periods].reverse().map((p) => (
          <SelectItem key={p} value={p}>
            {periodTitle(p)}
            {provisional?.(p) && <span className="ml-1 text-[12px] text-[var(--tone-amber-fg)]">· dastlabki</span>}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
}

/** "Faqat qabul qilinganlar" almashtirgichi (chip ko'rinishida) */
export function AcceptedToggle({ value, onChange, className }: { value: boolean; onChange: (v: boolean) => void; variant?: Variant; className?: string }) {
  return (
    <label
      className={cn(
        'flex h-10 cursor-pointer items-center gap-2.5 rounded-[10px] border border-input bg-card px-3 text-[13px] font-medium shadow-[var(--shadow-xs)] transition-colors select-none hover:bg-secondary',
        value && 'border-[var(--color-primary-ghost)] bg-[var(--color-primary-soft)] text-[var(--color-primary-hex)] hover:bg-[var(--color-primary-soft)]',
        className,
      )}
      title="O'chirilsa — yuborilgan (ko'rib chiqilayotgan) hisobotlar ham hisobga olinadi"
    >
      <Switch size="sm" checked={value} onCheckedChange={onChange} />
      <span className="whitespace-nowrap">Faqat qabul qilinganlar</span>
    </label>
  );
}

/** Trendora "Filter" tugmasi: ma'lumot manbai sozlamasi popover ichida */
export function DataFilter({ acceptedOnly, onAcceptedOnly, children }: { acceptedOnly: boolean; onAcceptedOnly: (v: boolean) => void; children?: ReactNode }) {
  return (
    <Popover>
      <PopoverTrigger asChild>
        <Button variant="outline" className="relative">
          <ListFilter /> Filtr
          {acceptedOnly && <span className="absolute -top-1 -right-1 size-2.5 rounded-full bg-[var(--brand)] ring-2 ring-card" aria-label="Filtr faol" />}
        </Button>
      </PopoverTrigger>
      <PopoverContent align="end" className="w-80 p-0">
        <div className="border-b px-4 py-3">
          <div className="text-[14px] font-semibold">Ma&apos;lumotlar filtri</div>
          <div className="text-[12.5px] text-muted-foreground">Ko&apos;rsatkichlar qaysi hisobotlar asosida hisoblanadi</div>
        </div>
        <div className="space-y-1 p-2">
          {(
            [
              [false, 'Barcha yuborilgan hisobotlar', "Ko'rib chiqilayotganlar ham hisobga olinadi"],
              [true, 'Faqat qabul qilinganlar', 'Tasdiqlangan rasmiy ma\'lumotlar'],
            ] as const
          ).map(([v, title, desc]) => (
            <button
              key={String(v)}
              type="button"
              onClick={() => onAcceptedOnly(v)}
              className={cn('flex w-full items-start gap-3 rounded-[10px] px-3 py-2.5 text-left transition-colors hover:bg-secondary', acceptedOnly === v && 'bg-secondary')}
            >
              <span
                className={cn(
                  'mt-0.5 flex size-4 shrink-0 items-center justify-center rounded-full border',
                  acceptedOnly === v ? 'border-[var(--brand)] bg-primary text-white' : 'border-input bg-card',
                )}
              >
                {acceptedOnly === v && <Check className="size-2.5" strokeWidth={3} />}
              </span>
              <span className="min-w-0">
                <span className="block text-[13.5px] font-medium">{title}</span>
                <span className="block text-[12px] text-muted-foreground">{desc}</span>
              </span>
            </button>
          ))}
        </div>
        {children && <div className="border-t p-3">{children}</div>}
      </PopoverContent>
    </Popover>
  );
}
