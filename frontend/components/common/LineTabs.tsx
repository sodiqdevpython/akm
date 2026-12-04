'use client';

// Sahifa darajasidagi chiziqli tablar (pastki chiziq bilan, faol — ko'k) — Trendora uslubi.

import type { ComponentProps } from 'react';
import { TabsList, TabsTrigger } from '@/components/ui/tabs';
import { cn } from '@/lib/utils';

export function LineTabsList({ className, ...props }: ComponentProps<typeof TabsList>) {
  return <TabsList variant="line" className={cn('h-10! w-full justify-start gap-6 rounded-none border-b p-0', className)} {...props} />;
}

export function LineTabsTrigger({ className, ...props }: ComponentProps<typeof TabsTrigger>) {
  return (
    <TabsTrigger
      className={cn(
        'h-full flex-none rounded-none px-0.5 text-[14px] font-medium text-muted-foreground data-active:text-[var(--color-primary-hex)] group-data-horizontal/tabs:after:bottom-[-1px] after:bg-[var(--brand)]',
        className,
      )}
      {...props}
    />
  );
}

export function Count({ n, className }: { n: number; className?: string }) {
  return <span className={cn('ml-1.5 inline-flex h-5 min-w-5 items-center justify-center rounded-full bg-secondary px-1.5 text-[11px] font-semibold text-muted-foreground tabular', className)}>{n}</span>;
}
