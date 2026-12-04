'use client';

import { useState } from 'react';
import { AlertTriangle, CheckCircle2, ChevronDown, ChevronRight, Circle, Sigma } from 'lucide-react';
import { cn } from '@/lib/utils';
import { formatNumber, type PyramidNode } from '@/lib/validation';

/**
 * Ko'rsatkichlar piramidasi: kichik kategoriyalar → kategoriya → jami.
 * Ota tugun bosilsa — mos kataklar grid'da yonadi.
 */
export function PyramidView({ nodes, onHighlight, active }: { nodes: PyramidNode[]; onHighlight: (node: PyramidNode) => void; active?: string | null }) {
  const warn = countWarn(nodes);
  return (
    <div className="text-[12.5px]">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b px-4 py-3 text-[12.5px] text-muted-foreground">
        <span>Qator daraxti bo&apos;yicha yig&apos;indilar</span>
        {warn ? (
          <span className="inline-flex h-[22px] items-center gap-1 rounded-full bg-[var(--tone-amber-bg)] px-2 text-[12px] font-medium text-[var(--tone-amber-fg)]">
            <AlertTriangle className="size-3" /> {warn} ta nomuvofiqlik
          </span>
        ) : (
          <span className="inline-flex h-[22px] items-center gap-1 rounded-full bg-[var(--tone-green-bg)] px-2 text-[12px] font-medium text-[var(--tone-green-fg)]">
            <CheckCircle2 className="size-3" /> Barcha tugunlar mos
          </span>
        )}
      </div>
      <ul className="p-2">
        {nodes.map((n) => (
          <Node key={n.code} n={n} onHighlight={onHighlight} active={active} />
        ))}
      </ul>
    </div>
  );
}

function countWarn(nodes: PyramidNode[]): number {
  return nodes.reduce((s, n) => s + (n.issues.length ? 1 : 0) + countWarn(n.children), 0);
}

function Node({ n, onHighlight, active }: { n: PyramidNode; onHighlight: (node: PyramidNode) => void; active?: string | null }) {
  const [open, setOpen] = useState(n.depth < 1 || n.status === 'warn');
  const hasKids = n.children.length > 0;
  return (
    <li>
      <div
        className={cn('flex cursor-pointer items-start gap-1.5 rounded-[8px] px-1.5 py-1.5 transition-colors hover:bg-secondary', active === n.code && 'bg-[var(--color-primary-soft)] hover:bg-[var(--color-primary-soft)]')}
        style={{ paddingLeft: 4 + n.depth * 12 }}
        onClick={() => onHighlight(n)}
      >
        {hasKids ? (
          <button
            className="-my-0.5 -ml-1 flex size-5 shrink-0 items-center justify-center rounded text-muted-foreground transition-colors hover:bg-card hover:text-foreground"
            onClick={(e) => {
              e.stopPropagation();
              setOpen((o) => !o);
            }}
            aria-label="Ochish/yig'ish"
          >
            {open ? <ChevronDown className="size-3" /> : <ChevronRight className="size-3" />}
          </button>
        ) : (
          <span className="w-4 shrink-0" />
        )}
        {n.status === 'warn' ? (
          <AlertTriangle className="mt-0.5 size-3.5 shrink-0 text-[var(--series-3)]" />
        ) : n.status === 'ok' ? (
          <CheckCircle2 className="mt-0.5 size-3.5 shrink-0 text-[var(--series-4)]" />
        ) : (
          <Circle className="mt-0.5 size-3 shrink-0 text-muted-foreground/50" />
        )}
        <div className="min-w-0 flex-1">
          <div className={cn('truncate', hasKids && 'font-medium')}>
            <span className="font-mono text-[10px] text-muted-foreground">{n.code}</span> {n.label}
            {n.relation === 'sum' && <Sigma className="ml-1 inline size-3 text-[var(--color-primary-hex)]" />}
            {n.relation === 'subset' && <span className="ml-1 text-[13px] leading-none font-semibold text-[var(--color-primary-hex)]" title="Shundan">⊂</span>}
          </div>
          {n.issues.slice(0, 3).map((i) => (
            <div key={`${i.col}-${i.child ?? ''}`} className="mt-0.5 text-[11.5px] text-[var(--tone-amber-fg)]">
              {i.kind === 'sum' ? (
                <>
                  {i.colLabel}: kiritilgan {formatNumber(i.entered)}, bolalar yig&apos;indisi {formatNumber(i.expected)}, farq{' '}
                  <b>
                    {i.diff > 0 ? '+' : ''}
                    {formatNumber(i.diff)}
                  </b>
                </>
              ) : (
                <>
                  {i.child} «shundan» {formatNumber(i.entered)} &gt; umumiy {formatNumber(i.expected)} ({i.colLabel})
                </>
              )}
            </div>
          ))}
          {n.issues.length > 3 && <div className="text-[11.5px] text-[var(--tone-amber-fg)]">yana {n.issues.length - 3} ta ustunda</div>}
        </div>
      </div>
      {open && hasKids && (
        <ul>
          {n.children.map((c) => (
            <Node key={c.code} n={c} onHighlight={onHighlight} active={active} />
          ))}
        </ul>
      )}
    </li>
  );
}
