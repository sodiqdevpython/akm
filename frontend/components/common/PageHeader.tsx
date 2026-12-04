import type { ReactNode } from 'react';
import { cn } from '@/lib/utils';

/** Sahifa sarlavhasi (Trendora): sarlavha + izoh chapda, amallar o'ngda */
export function PageHeader({
  title,
  description,
  actions,
  className,
  children,
  eyebrow,
}: {
  title: ReactNode;
  description?: ReactNode;
  actions?: ReactNode;
  className?: string;
  children?: ReactNode;
  /** eski API bilan moslik uchun — yangi uslubda ko'rsatilmaydi */
  icon?: ReactNode;
  eyebrow?: ReactNode;
}) {
  return (
    // mb-0 ota-onaning space-y oralig'ini ham o'chirib qo'yardi — shuning uchun e'tiborga olinmaydi
    <div className={cn('mb-6 flex flex-col gap-3 md:flex-row md:items-center md:justify-between', className?.replace(/(^|\s)mb-0(?=\s|$)/g, ' '))}>
      <div className="min-w-0">
        {eyebrow && <div className="mono-label mb-1">{eyebrow}</div>}
        <h1 className="text-[20px] leading-tight font-semibold tracking-[-0.02em] text-foreground md:text-[22px]">{title}</h1>
        {description && <div className="mt-1 text-[14px] text-muted-foreground">{description}</div>}
        {children}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2.5">{actions}</div>}
    </div>
  );
}

/** Ko'rinmas sahifa sarlavhasi: sahifada PageHeader bo'lmasa, yuqori paneldagi nom bilan bir xil yagona <h1> */
export function PageTitle({ children }: { children: ReactNode }) {
  return <h1 className="sr-only">{children}</h1>;
}

/** Karta-bo'lim (Trendora vidjeti): sarlavha qatori pastki chiziq bilan ajratilgan, amallar o'ngda */
export function Section({
  title,
  actions,
  children,
  className,
  description,
  bodyClassName,
  icon,
}: {
  title?: ReactNode;
  actions?: ReactNode;
  children: ReactNode;
  className?: string;
  description?: ReactNode;
  bodyClassName?: string;
  /** sarlavha oldidagi kichik ikonka */
  icon?: ReactNode;
}) {
  return (
    <section className={cn('min-w-0 rounded-2xl border bg-card shadow-[var(--shadow-card)]', className)}>
      {(title || actions) && (
        <div className="flex min-h-[60px] flex-wrap items-center justify-between gap-x-3 gap-y-2 border-b px-5 py-3">
          <div className="flex min-w-0 flex-1 basis-32 items-center gap-2.5">
            {icon && <span className="flex size-8 shrink-0 items-center justify-center rounded-lg border bg-card text-muted-foreground shadow-[var(--shadow-xs)] [&_svg]:size-4">{icon}</span>}
            <div className="min-w-0">
              {title && <h2 className="text-[16px] leading-6 font-semibold tracking-[-0.01em] text-foreground">{title}</h2>}
              {description && <div className="text-[13px] leading-5 text-muted-foreground">{description}</div>}
            </div>
          </div>
          {actions && <div className="flex shrink-0 flex-wrap items-center gap-2">{actions}</div>}
        </div>
      )}
      <div className={cn('p-5', bodyClassName)}>{children}</div>
    </section>
  );
}
