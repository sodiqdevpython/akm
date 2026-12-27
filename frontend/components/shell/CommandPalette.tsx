'use client';

// ⌘K / Ctrl+K — sahifalar, hisobotlar, shablonlar va hududlar bo'yicha tez o'tish.

import { useEffect, useMemo, type ReactNode } from 'react';
import { useRouter } from 'next/navigation';
import { ArrowDown, ArrowUp, Building2, CornerDownLeft, FileText, Map, PencilRuler } from 'lucide-react';
import type { Role } from '@/types';
import { Command, CommandDialog, CommandEmpty, CommandGroup, CommandInput, CommandItem, CommandList, CommandSeparator, CommandShortcut } from '@/components/ui/command';
import { cn } from '@/lib/utils';
import { useT } from '@/lib/i18n/react';
import { useCurrentOrg, useOrgActiveCampaign, useOrgSubmissions, useRegions, useSource, useTemplates } from '@/services/hooks';
import { NAV } from './nav';
import { guardedPush } from './navGuard';

export function CommandPalette({ role, open, onOpenChange }: { role: Role; open: boolean; onOpenChange: (o: boolean) => void }) {
  const t = useT();
  const router = useRouter();
  const org = useCurrentOrg();
  const campaign = useOrgActiveCampaign(role === 'akm' ? org?.id : null);
  const subs = useOrgSubmissions(campaign?.id, org?.id);
  const src = useSource();
  const templates = useTemplates();
  const regions = useRegions();

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        onOpenChange(!open);
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [open, onOpenChange]);

  const go = (href: string) => {
    onOpenChange(false);
    guardedPush(router, href);
  };

  // guruh sarlavhalari: kichik, katta harfli; ikonka — rangli kichik plitkada
  const group = '**:[[cmdk-group-heading]]:px-3 **:[[cmdk-group-heading]]:pt-3 **:[[cmdk-group-heading]]:text-[11.5px] **:[[cmdk-group-heading]]:font-medium **:[[cmdk-group-heading]]:tracking-[0.02em] **:[[cmdk-group-heading]]:uppercase **:[[cmdk-group-heading]]:text-[var(--color-text-faint)] **:[[cmdk-item]]:gap-3 **:[[cmdk-item]]:rounded-[10px] **:[[cmdk-item]]:px-3 **:[[cmdk-item]]:py-2 **:[[cmdk-item]]:text-[15px]';
  const tile = (cls: string) => cn('flex size-8 shrink-0 items-center justify-center rounded-lg border bg-card shadow-[var(--shadow-xs)] [&_svg]:size-4!', cls);

  const tpls = useMemo(() => templates.filter((x) => x.status !== 'archived').sort((a, b) => a.code.localeCompare(b.code, 'uz', { numeric: true })), [templates]);

  return (
    <CommandDialog open={open} onOpenChange={onOpenChange} title="Qidirish" description="Sahifa yoki hisobotni toping">
      <Command>
        <CommandInput placeholder="Sahifa, shakl yoki hududni qidiring…" />
        <CommandList className="max-h-[420px] px-1 pb-2">
          <CommandEmpty>
            <span className="block font-medium">Hech narsa topilmadi</span>
            <span className="mt-0.5 block text-xs text-muted-foreground">Boshqa so&apos;z bilan qidirib ko&apos;ring</span>
          </CommandEmpty>
          <CommandGroup heading="Sahifalar" className={group}>
            {NAV[role]
              .flatMap((s) => s.items)
              .filter((it) => !it.onlyRegional || org?.level === 'region')
              .map((it) => (
                <CommandItem key={it.href} value={`${t(it.label)} ${it.href}`} onSelect={() => go(it.href)}>
                  <span className={tile('text-[var(--color-primary-hex)]')}>
                    <it.icon />
                  </span>
                  {t(it.label)}
                </CommandItem>
              ))}
          </CommandGroup>
          {role === 'akm' && subs.length > 0 && <CommandSeparator />}
          {role === 'akm' && subs.length > 0 && (
            <CommandGroup heading={campaign?.title} className={group}>
              {subs.map((s) => {
                const tp = src.template(s.templateId)!;
                return (
                  <CommandItem key={s.id} value={`${tp.code} ${tp.title}`} onSelect={() => go(`/akm/reports/${s.id}`)}>
                    <span className={tile('text-[var(--tone-green-fg)]')}>
                      <FileText />
                    </span>
                    <span className="font-mono text-xs font-semibold">{tp.code}</span> <span className="truncate">{tp.title}</span>
                  </CommandItem>
                );
              })}
            </CommandGroup>
          )}
          {role === 'manager' && <CommandSeparator />}
          {role === 'manager' && (
            <CommandGroup heading="Konstruktor" className={group}>
              {tpls.map((tp) => (
                <CommandItem key={tp.id} value={`shablon ${tp.code} ${tp.title} v${tp.version}`} onSelect={() => go(`/manager/templates/${tp.id}`)}>
                  <span className={tile('text-[var(--tone-violet-fg)]')}>
                    <PencilRuler />
                  </span>
                  <span className="font-mono text-xs font-semibold">{tp.code}</span> <span className="truncate">{tp.title}</span>
                  <CommandShortcut>v{tp.version}</CommandShortcut>
                </CommandItem>
              ))}
            </CommandGroup>
          )}
          {role !== 'akm' && <CommandSeparator />}
          {role !== 'akm' && (
            <CommandGroup heading="Hududlar" className={group}>
              {regions.map((r) => (
                <CommandItem key={r.id} value={`hudud ${r.name}`} onSelect={() => go(role === 'leader' ? `/leader/regions/${r.id}` : `/manager/organizations?region=${r.id}`)}>
                  <span className={tile('text-[var(--tone-sky-fg)]')}>{role === 'leader' ? <Map /> : <Building2 />}</span>
                  {r.name}
                  <CommandShortcut>{role === 'leader' ? 'hudud' : 'pasport'}</CommandShortcut>
                </CommandItem>
              ))}
            </CommandGroup>
          )}
        </CommandList>
        <div className="flex items-center justify-end gap-4 border-t bg-[var(--color-subtle)] px-4 py-3 text-[12.5px] text-muted-foreground">
          <span className="inline-flex items-center gap-1">
            <Kbd>
              <ArrowUp className="size-3" />
            </Kbd>
            <Kbd>
              <ArrowDown className="size-3" />
            </Kbd>
            tanlash
          </span>
          <span className="inline-flex items-center gap-1">
            <Kbd>
              <CornerDownLeft className="size-3" />
            </Kbd>
            ochish
          </span>
          <span className="inline-flex items-center gap-1">
            <Kbd>Esc</Kbd> yopish
          </span>
        </div>
      </Command>
    </CommandDialog>
  );
}

function Kbd({ children }: { children: ReactNode }) {
  return <kbd className="inline-flex h-6 min-w-6 items-center justify-center rounded-md border bg-card px-1.5 font-sans text-[11px] font-medium shadow-[var(--shadow-xs)]">{children}</kbd>;
}
