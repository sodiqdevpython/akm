'use client';

import { useMemo, useState, type KeyboardEvent, type MouseEvent, type ReactNode } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { ArrowDown, ArrowUp, ArrowUpDown, ChevronLeft, ChevronRight, Download, Search } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Checkbox } from '@/components/ui/checkbox';
import { cn } from '@/lib/utils';
import { EmptyState, TableSkeleton } from './states';

export interface Column<T> {
  key: string;
  header: ReactNode;
  cell: (row: T) => ReactNode;
  /** saralash qiymati; berilmasa saralanmaydi */
  sort?: (row: T) => string | number | null | undefined;
  /** Excel eksport qiymati */
  exportValue?: (row: T) => string | number | null | undefined;
  exportHeader?: string;
  align?: 'left' | 'right' | 'center';
  className?: string;
  headClassName?: string;
  hideBelow?: 'sm' | 'md' | 'lg' | 'xl' | '2xl';
}

interface Props<T> {
  rows: T[];
  columns: Column<T>[];
  rowKey: (row: T) => string;
  searchText?: (row: T) => string;
  searchPlaceholder?: string;
  toolbar?: ReactNode;
  pageSize?: number;
  loading?: boolean;
  onRowClick?: (row: T) => void;
  /** qator manzili: asosiy ustundagi katak haqiqiy havolaga aylanadi (klaviatura va "yangi oynada ochish" uchun),
   *  qatorning istalgan joyini bosish ham shu manzilga olib boradi (onRowClick berilmagan bo'lsa) */
  rowHref?: (row: T) => string;
  /** havola qo'yiladigan ustun kaliti (standart — birinchi ustun) */
  primaryColumn?: string;
  /** qator uchun ekran o'quvchi nomi (havola/qator aria-label) */
  rowLabel?: (row: T) => string;
  exportName?: string;
  emptyTitle?: string;
  emptyDescription?: string;
  initialSort?: { key: string; dir: 'asc' | 'desc' };
  selectable?: boolean;
  selected?: Set<string>;
  onSelectedChange?: (s: Set<string>) => void;
  bulkActions?: ReactNode;
  dense?: boolean;
  rowClassName?: (row: T) => string | undefined;
  /** berilsa — karta ichida sarlavha qatori (Trendora "Team Tables"), toolbar va qidiruv o'ng tomonda */
  title?: ReactNode;
  description?: ReactNode;
}

function pageList(cur: number, pages: number): number[] {
  if (pages <= 7) return Array.from({ length: pages }, (_, i) => i);
  const set = new Set([0, 1, cur - 1, cur, cur + 1, pages - 1].filter((p) => p >= 0 && p < pages));
  const list = [...set].sort((a, b) => a - b);
  const out: number[] = [];
  list.forEach((p, i) => {
    if (i && p - list[i - 1] > 1) out.push(-1);
    out.push(p);
  });
  return out;
}

const HIDE: Record<string, string> = { sm: 'hidden sm:table-cell', md: 'hidden md:table-cell', lg: 'hidden lg:table-cell', xl: 'hidden xl:table-cell', '2xl': 'hidden 2xl:table-cell' };

export function DataTable<T>({
  rows,
  columns,
  rowKey,
  searchText,
  searchPlaceholder = 'Qidirish…',
  toolbar,
  pageSize = 25,
  loading,
  onRowClick,
  rowHref,
  primaryColumn,
  rowLabel,
  exportName,
  emptyTitle = "Ma'lumot topilmadi",
  emptyDescription,
  initialSort,
  selectable,
  selected,
  onSelectedChange,
  bulkActions,
  dense,
  rowClassName,
  title,
  description,
}: Props<T>) {
  const [q, setQ] = useState('');
  const [sort, setSort] = useState(initialSort ?? null);
  const [page, setPage] = useState(0);
  const [size, setSize] = useState(pageSize);
  const router = useRouter();
  const primaryKey = primaryColumn ?? columns[0]?.key;
  const activate = rowHref || onRowClick ? (r: T) => (onRowClick ? onRowClick(r) : router.push(rowHref!(r))) : undefined;

  const filtered = useMemo(() => {
    const needle = q.trim().toLowerCase();
    let out = needle && searchText ? rows.filter((r) => searchText(r).toLowerCase().includes(needle)) : rows;
    if (sort) {
      const col = columns.find((c) => c.key === sort.key);
      if (col?.sort) {
        const f = col.sort;
        out = [...out].sort((a, b) => {
          const va = f(a);
          const vb = f(b);
          if (va === vb) return 0;
          if (va === null || va === undefined) return 1;
          if (vb === null || vb === undefined) return -1;
          const cmp = typeof va === 'number' && typeof vb === 'number' ? va - vb : String(va).localeCompare(String(vb), 'uz');
          return sort.dir === 'asc' ? cmp : -cmp;
        });
      }
    }
    return out;
  }, [rows, q, sort, columns, searchText]);

  const pages = Math.max(1, Math.ceil(filtered.length / size));
  const cur = Math.min(page, pages - 1);
  const visible = filtered.slice(cur * size, cur * size + size);

  const toggleSort = (key: string) => {
    setSort((s) => (s?.key === key ? (s.dir === 'asc' ? { key, dir: 'desc' } : null) : { key, dir: 'asc' }));
  };

  const doExport = async () => {
    const cols = columns.filter((c) => c.exportValue);
    // xlsx kutubxonasi og'ir — faqat eksport bosilganda yuklanadi
    const { exportRowsToExcel } = await import('@/lib/excel/simple');
    exportRowsToExcel(
      exportName ?? 'jadval',
      cols.map((c) => c.exportHeader ?? (typeof c.header === 'string' ? c.header : c.key)),
      filtered.map((r) => cols.map((c) => c.exportValue!(r) ?? '')),
    );
  };

  const allSelected = selectable && visible.length > 0 && visible.every((r) => selected?.has(rowKey(r)));

  const controls = (
    <>
        {toolbar}
        <div className="flex w-full flex-wrap items-center gap-2 sm:ml-auto sm:w-auto">
          {searchText && (
            <div className="relative min-w-0 flex-1 sm:w-64 sm:flex-none">
              <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground" />
              <Input
                value={q}
                onChange={(e) => {
                  setQ(e.target.value);
                  setPage(0);
                }}
                placeholder={searchPlaceholder}
                className="h-10 pl-9 text-sm"
              />
            </div>
          )}
          {selectable && selected && selected.size > 0 && (
            <div className="flex items-center gap-2 text-xs text-muted-foreground">
              <span>{selected.size} ta tanlandi</span>
              {bulkActions}
            </div>
          )}
          {exportName && columns.some((c) => c.exportValue) && (
            <Button variant="outline" onClick={() => void doExport()} disabled={!filtered.length}>
              <Download /> Eksport
            </Button>
          )}
        </div>
    </>
  );

  return (
    <div className="space-y-3">
      {!title && <div className="flex flex-wrap items-center gap-2">{controls}</div>}
      {loading ? (
        <TableSkeleton />
      ) : filtered.length === 0 ? (
        title ? (
          <div className="overflow-hidden rounded-2xl border bg-card shadow-[var(--shadow-card)]">
            <CardHead title={title} description={description} controls={controls} />
            <EmptyState title={emptyTitle} description={emptyDescription} className="m-4 mt-1" />
          </div>
        ) : (
          <EmptyState title={emptyTitle} description={emptyDescription} />
        )
      ) : (
        <div className="overflow-hidden rounded-2xl border bg-card shadow-[var(--shadow-card)]">
          {title && <CardHead title={title} description={description} controls={controls} />}
          <div className={cn('overflow-x-auto px-4 pb-1', title ? 'pt-1' : 'pt-4')}>
          <table className="w-full border-separate border-spacing-0 text-sm">
            <thead className="sticky top-0 z-10">
              <tr className="[&>th]:border-y [&>th]:bg-secondary [&>th:first-child]:rounded-l-[10px] [&>th:first-child]:border-l [&>th:last-child]:rounded-r-[10px] [&>th:last-child]:border-r">
                {selectable && (
                  <th className="w-8 pr-1 pl-3">
                    <Checkbox
                      checked={Boolean(allSelected)}
                      onCheckedChange={(v) => {
                        const next = new Set(selected);
                        for (const r of visible) {
                          if (v) next.add(rowKey(r));
                          else next.delete(rowKey(r));
                        }
                        onSelectedChange?.(next);
                      }}
                      aria-label="Barchasini tanlash"
                    />
                  </th>
                )}
                {columns.map((c) => (
                  <th
                    key={c.key}
                    className={cn(
                      'h-10 px-3.5 text-left text-[13px] font-medium whitespace-nowrap text-muted-foreground',
                      c.align === 'right' && 'text-right',
                      c.align === 'center' && 'text-center',
                      c.hideBelow && HIDE[c.hideBelow],
                      c.headClassName,
                    )}
                  >
                    {c.sort ? (
                      <button type="button" onClick={() => toggleSort(c.key)} className="inline-flex items-center gap-1 hover:text-foreground">
                        {c.header}
                        {sort?.key === c.key ? sort.dir === 'asc' ? <ArrowUp className="size-3" /> : <ArrowDown className="size-3" /> : <ArrowUpDown className="size-3 opacity-40" />}
                      </button>
                    ) : (
                      c.header
                    )}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {visible.map((r) => {
                const k = rowKey(r);
                const href = rowHref?.(r);
                // havolasiz, lekin bosiladigan qator — klaviatura bilan ham ochiladi (Tab → Enter/Bo'sh joy)
                const rowFocusable = Boolean(activate && !href);
                return (
                  <tr
                    key={k}
                    onClick={
                      activate
                        ? (e: MouseEvent<HTMLTableRowElement>) => {
                            // katak ichidagi o'z tugma/havolalari o'z ishini qiladi
                            if ((e.target as HTMLElement).closest('a,button,input,select,textarea,label,[role=checkbox],[role=switch]')) return;
                            if (href && !onRowClick && (e.metaKey || e.ctrlKey)) {
                              window.open(href, '_blank', 'noopener');
                              return;
                            }
                            activate(r);
                          }
                        : undefined
                    }
                    tabIndex={rowFocusable ? 0 : undefined}
                    aria-label={rowFocusable ? rowLabel?.(r) : undefined}
                    onKeyDown={
                      rowFocusable
                        ? (e: KeyboardEvent<HTMLTableRowElement>) => {
                            if (e.target !== e.currentTarget) return;
                            if (e.key === 'Enter' || e.key === ' ') {
                              e.preventDefault();
                              activate!(r);
                            }
                          }
                        : undefined
                    }
                    className={cn(
                      'group/row transition-colors [&>td]:border-b [&:last-child>td]:border-b-0 hover:[&>td]:bg-secondary/60',
                      activate && 'cursor-pointer',
                      rowFocusable && 'outline-none focus-visible:[&>td]:bg-secondary/60 focus-visible:[&>td:first-child]:shadow-[inset_3px_0_0_var(--brand)]',
                      rowClassName?.(r),
                    )}
                  >
                    {selectable && (
                      <td className="pr-1 pl-3" onClick={(e) => e.stopPropagation()}>
                        <Checkbox
                          checked={selected?.has(k) ?? false}
                          onCheckedChange={(v) => {
                            const next = new Set(selected);
                            if (v) next.add(k);
                            else next.delete(k);
                            onSelectedChange?.(next);
                          }}
                          aria-label="Tanlash"
                        />
                      </td>
                    )}
                    {columns.map((c) => (
                      <td
                        key={c.key}
                        className={cn(
                          dense ? 'px-3.5 py-2.5' : 'px-3.5 py-3.5',
                          'align-middle',
                          c.align === 'right' && 'text-right tabular',
                          c.align === 'center' && 'text-center',
                          c.hideBelow && HIDE[c.hideBelow],
                          c.className,
                        )}
                      >
                        {href && c.key === primaryKey ? (
                          <Link
                            href={href}
                            aria-label={rowLabel?.(r)}
                            className="-m-1 block rounded-md p-1 text-inherit no-underline outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
                          >
                            {c.cell(r)}
                          </Link>
                        ) : (
                          c.cell(r)
                        )}
                      </td>
                    ))}
                  </tr>
                );
              })}
            </tbody>
          </table>
          </div>
          {filtered.length > 10 && (
            <div className="flex flex-wrap items-center justify-between gap-3 border-t px-5 py-3.5 text-[13.5px] text-muted-foreground">
              <span className="tabular">
                <span className="font-medium text-foreground">{cur * size + 1}–{Math.min(filtered.length, (cur + 1) * size)}</span> ko&apos;rsatilmoqda, jami{' '}
                <span className="font-medium text-foreground">{filtered.length.toLocaleString('ru-RU').replace(/\u00a0/g, ' ')}</span>
              </span>
              {pages > 1 && (
                <div className="flex items-center gap-1.5">
                  <Button variant="outline" size="icon-sm" onClick={() => setPage(cur - 1)} disabled={cur === 0} aria-label="Oldingi sahifa">
                    <ChevronLeft />
                  </Button>
                  {pageList(cur, pages).map((p, i) =>
                    p === -1 ? (
                      <span key={`e${i}`} className="px-1.5">
                        …
                      </span>
                    ) : (
                      <button
                        key={p}
                        onClick={() => setPage(p)}
                        className={cn('h-8 min-w-8 rounded-lg border px-2 text-[13px] font-medium tabular transition', p === cur ? 'border-primary bg-primary text-primary-foreground' : 'bg-card text-foreground hover:bg-secondary')}
                      >
                        {p + 1}
                      </button>
                    ),
                  )}
                  <Button variant="outline" size="icon-sm" onClick={() => setPage(cur + 1)} disabled={cur >= pages - 1} aria-label="Keyingi sahifa">
                    <ChevronRight />
                  </Button>
                </div>
              )}
              <label className="flex h-8 items-center gap-2 rounded-lg border bg-card pl-2.5 text-foreground">
                Sahifada
                <select
                  value={size}
                  onChange={(e) => {
                    setSize(Number(e.target.value));
                    setPage(0);
                  }}
                  className="h-full rounded-r-lg border-l bg-transparent px-2 text-foreground outline-none"
                >
                  {[10, 25, 50, 100].map((n) => (
                    <option key={n} value={n}>
                      {n}
                    </option>
                  ))}
                </select>
              </label>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

function CardHead({ title, description, controls }: { title: ReactNode; description?: ReactNode; controls: ReactNode }) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 px-5 pt-4 pb-3">
      <div className="min-w-0">
        <h2 className="text-[16px] leading-6 font-semibold tracking-[-0.01em]">{title}</h2>
        {description && <div className="text-[13px] text-muted-foreground">{description}</div>}
      </div>
      <div className="flex flex-wrap items-center gap-2">{controls}</div>
    </div>
  );
}
