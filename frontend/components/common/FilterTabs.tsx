'use client';

// Filtr/ko'rinish almashtirgich — tablarga o'xshaydi, lekin semantikasi "bittasini tanlash" (radiogroup).
// Radix Tabs'dan farqli: TabsContent talab qilinmaydi, ekran o'quvchi uchun role="radio" + aria-checked.
// Ko'rinish: "segmented" — kulrang konteyner va oq faol "pill" (TabsList default), "line" — pastki chiziqli (LineTabs).

import { useEffect, useRef, useState, type ReactNode } from 'react';
import { ToggleGroup, ToggleGroupItem } from '@/components/ui/toggle-group';
import { cn } from '@/lib/utils';
import { Count } from './LineTabs';

export interface FilterOption<V extends string> {
  value: V;
  label: ReactNode;
  /** ixtiyoriy son nishoni */
  count?: number;
  countClassName?: string;
  disabled?: boolean;
  /** ikonka-faqat variantlar uchun nom */
  ariaLabel?: string;
  className?: string;
}

const LIST = {
  segmented: 'h-10 w-fit max-w-full items-center gap-0.5 rounded-[10px] border bg-secondary p-1 text-muted-foreground',
  line: 'h-10 w-full items-stretch justify-start gap-6 rounded-none border-b p-0 max-sm:gap-4',
} as const;

const ITEM = {
  segmented:
    'h-full min-w-0 flex-none gap-1.5 rounded-[7px] border border-transparent bg-transparent px-3 py-0.5 text-sm font-medium text-muted-foreground hover:bg-transparent hover:text-foreground data-[state=on]:bg-card data-[state=on]:text-foreground data-[state=on]:shadow-[var(--shadow-xs)] dark:data-[state=on]:border-input focus-visible:border-ring focus-visible:ring-[3px] focus-visible:ring-ring/50',
  line:
    "relative h-full min-w-0 flex-none gap-1.5 rounded-none bg-transparent px-0.5 text-[14px] font-medium text-muted-foreground hover:bg-transparent hover:text-foreground data-[state=on]:bg-transparent data-[state=on]:text-[var(--color-primary-hex)] after:absolute after:inset-x-0 after:bottom-[-1px] after:h-0.5 after:bg-[var(--brand)] after:opacity-0 after:transition-opacity after:content-[''] data-[state=on]:after:opacity-100 focus-visible:ring-[3px] focus-visible:ring-ring/50",
} as const;

export function FilterTabs<V extends string>({
  value,
  onValueChange,
  options,
  label,
  variant = 'segmented',
  className,
  itemClassName,
}: {
  value: V;
  onValueChange: (v: V) => void;
  options: FilterOption<V>[];
  /** guruh nomi (ekran o'quvchi uchun), masalan "Holat bo'yicha" */
  label: string;
  variant?: 'segmented' | 'line';
  className?: string;
  itemClassName?: string;
}) {
  // sig'masa (mobil) — gorizontal aylantiriladi va o'ng chetda so'nish ko'rsatiladi ("davomi bor")
  const ref = useRef<HTMLDivElement>(null);
  const [overflow, setOverflow] = useState(false);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const check = () => setOverflow(el.scrollWidth - el.scrollLeft - el.clientWidth > 2);
    check();
    const ro = new ResizeObserver(check);
    ro.observe(el);
    el.addEventListener('scroll', check, { passive: true });
    return () => {
      ro.disconnect();
      el.removeEventListener('scroll', check);
    };
  }, [options.length]);
  return (
    <ToggleGroup
      ref={ref}
      type="single"
      value={value}
      // bo'sh qiymat (faol elementni qayta bosish) — e'tiborsiz: doim bitta tanlangan bo'ladi
      onValueChange={(v) => v && onValueChange(v as V)}
      aria-label={label}
      className={cn(LIST[variant], 'overflow-x-auto [scrollbar-width:none] [&::-webkit-scrollbar]:hidden', overflow && '[mask-image:linear-gradient(to_right,black_82%,transparent)]', className)}
    >
      {options.map((o) => (
        <ToggleGroupItem key={o.value} value={o.value} disabled={o.disabled} aria-label={o.ariaLabel} className={cn(ITEM[variant], itemClassName, o.className)}>
          {o.label}
          {o.count !== undefined && <Count n={o.count} className={cn('ml-0', o.countClassName)} />}
        </ToggleGroupItem>
      ))}
    </ToggleGroup>
  );
}
