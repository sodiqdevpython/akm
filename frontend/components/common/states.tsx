'use client';

import type { ReactNode } from 'react';
import { AlertCircle, Inbox, RefreshCw } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Skeleton } from '@/components/ui/skeleton';
import { cn } from '@/lib/utils';

/** Trendora: ko'k halqali ikonka (bo'sh holat, auth sahifalari) */
export function IconHalo({ children, className, size = 'md' }: { children: ReactNode; className?: string; size?: 'md' | 'lg' }) {
  return (
    <div className={cn('relative flex items-center justify-center', size === 'lg' ? 'size-[88px]' : 'size-[68px]', className)}>
      <span className="absolute inset-0 rounded-full bg-[radial-gradient(circle,var(--color-primary-soft)_45%,transparent_72%)]" />
      <span className={cn('relative flex items-center justify-center rounded-full border border-[var(--color-primary-ghost)] bg-card text-[var(--color-primary-hex)] shadow-[0_0_0_6px_color-mix(in_oklab,var(--color-primary-soft),transparent_30%)]', size === 'lg' ? 'size-14 [&_svg]:size-6' : 'size-11 [&_svg]:size-5')}>
        {children}
      </span>
    </div>
  );
}

export function EmptyState({ title, description, icon, action, className }: { title: string; description?: string; icon?: ReactNode; action?: ReactNode; className?: string }) {
  return (
    <div className={cn('flex flex-col items-center justify-center gap-2 rounded-2xl border border-dashed bg-card px-6 py-12 text-center', className)}>
      <IconHalo className="mb-2">{icon ?? <Inbox />}</IconHalo>
      <div className="text-[15px] font-semibold">{title}</div>
      {description && <div className="max-w-md text-[13.5px] text-muted-foreground">{description}</div>}
      {action && <div className="mt-2">{action}</div>}
    </div>
  );
}

export function ErrorState({ title = 'Xatolik yuz berdi', description, onRetry, className }: { title?: string; description?: string; onRetry?: () => void; className?: string }) {
  return (
    <div className={cn('flex flex-col items-center justify-center gap-2 rounded-xl border border-red-200 bg-red-50/60 px-6 py-10 text-center dark:border-red-900 dark:bg-red-950/40', className)}>
      <AlertCircle className="size-6 text-red-600" />
      <div className="text-sm font-medium text-red-800 dark:text-red-200">{title}</div>
      {description && <div className="max-w-md text-xs text-red-700/80 dark:text-red-300/80">{description}</div>}
      {onRetry && (
        <Button size="sm" variant="outline" onClick={onRetry} className="mt-2">
          <RefreshCw /> Qayta urinish
        </Button>
      )}
    </div>
  );
}

export function PageSkeleton({ rows = 3 }: { rows?: number }) {
  return (
    <div className="space-y-4 p-1" aria-busy="true" aria-label="Yuklanmoqda">
      <Skeleton className="h-7 w-72" />
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        {Array.from({ length: 4 }).map((_, i) => (
          <Skeleton key={i} className="h-28 rounded-2xl" />
        ))}
      </div>
      {Array.from({ length: rows }).map((_, i) => (
        <Skeleton key={i} className="h-48 rounded-2xl" />
      ))}
    </div>
  );
}

export function TableSkeleton({ rows = 8, cols = 5 }: { rows?: number; cols?: number }) {
  return (
    <div className="space-y-2" aria-busy="true">
      <Skeleton className="h-8 w-full" />
      {Array.from({ length: rows }).map((_, i) => (
        <div key={i} className="flex gap-2">
          {Array.from({ length: cols }).map((__, j) => (
            <Skeleton key={j} className="h-7 flex-1" />
          ))}
        </div>
      ))}
    </div>
  );
}

export function ProgressLine({ value, className }: { value: number; className?: string }) {
  return (
    <div className={cn('h-1.5 w-full overflow-hidden rounded-full bg-[var(--chart-grid)]', className)}>
      <div className="h-full bg-primary transition-all" style={{ width: `${Math.round(value * 100)}%` }} />
    </div>
  );
}
