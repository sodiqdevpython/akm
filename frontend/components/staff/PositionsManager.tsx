'use client';

// Lavozimlar ma'lumotnomasi (faqat boshqaruvchi): qo'shish, nomini tuzatish, «boshqaruv xodimi» belgisi, faol / nofaol.
// AKMlar yangi lavozim qo'sha olmaydi — faqat ro'yxatdan tanlaydi. Lavozim o'chirilmaydi — nofaol qilinadi.

import { useEffect, useState } from 'react';
import { Loader2, Plus } from 'lucide-react';
import { toast } from 'sonner';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Switch } from '@/components/ui/switch';
import { Checkbox } from '@/components/ui/checkbox';
import { DataTable, type Column } from '@/components/common/DataTable';
import { FilterTabs } from '@/components/common/FilterTabs';
import { Section } from '@/components/common/PageHeader';
import { cn } from '@/lib/utils';
import { createPosition, fieldErrors, listDepartments, updatePosition, type Department, type Position } from '@/services/staff';

type Level = Department['level'];

/** Bo'limlar tuzilmasi (faqat ko'rish): AKM xodim kiritganda avval bo'lim, so'ng shu bo'limdagi lavozimni tanlaydi. */
function DepartmentsOverview() {
  const [level, setLevel] = useState<Level>('region');
  const [loaded, setLoaded] = useState<{ level: Level; list: Department[] } | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    let alive = true;
    listDepartments({ level })
      .then((list) => alive && (setLoaded({ level, list }), setError(null)))
      .catch((e) => alive && setError((e as Error).message));
    return () => {
      alive = false;
    };
  }, [level]);
  const list = loaded?.level === level ? loaded.list : null;

  return (
    <Section
      title="Bo'limlar tuzilmasi"
      description="Xodim kiritishda avval bo'lim, so'ng shu bo'limdagi lavozim tanlanadi. Ro'yxat tashkilot darajasiga qarab almashadi. Bo'lim va undagi lavozimlarni o'zgartirish — admin panelda («Bo'limlar», «Bo'lim lavozimlari»)."
      actions={
        <FilterTabs<Level>
          label="Daraja"
          value={level}
          onValueChange={setLevel}
          options={[
            { value: 'region', label: 'Viloyat AKM' },
            { value: 'district', label: 'Tuman (shahar) AKM' },
          ]}
        />
      }
    >
      {error ? (
        <div className="p-5 text-[13px] text-destructive">{error}</div>
      ) : !list ? (
        <div className="flex justify-center p-8 text-muted-foreground">
          <Loader2 className="animate-spin" />
        </div>
      ) : (
        <ol className="divide-y">
          {list.map((d) => (
            <li key={d.id} className={cn('space-y-2 px-5 py-3', d.parentId !== null && 'bg-secondary/40 pl-10')}>
              <div className="flex items-baseline justify-between gap-3">
                <span className={cn('text-[14px]', d.parentId === null ? 'font-semibold' : 'font-medium')}>{d.parentId !== null ? `↳ ${d.name}` : d.name}</span>
                <span className="shrink-0 text-[12px] text-muted-foreground">{d.employees ?? 0} xodim</span>
              </div>
              <div className="flex flex-wrap gap-1.5">
                {d.positions.map((p) => (
                  <span key={p.id} className={cn('rounded-full border px-2 py-0.5 text-[12px]', p.isManagement && 'border-violet-300 bg-violet-50 text-violet-800 dark:bg-violet-950/40 dark:text-violet-200')}>
                    {p.name}
                  </span>
                ))}
              </div>
            </li>
          ))}
        </ol>
      )}
    </Section>
  );
}

function NameCell({ p, onSaved }: { p: Position; onSaved: (p: Position) => void }) {
  const [value, setValue] = useState(p.name);
  const [seen, setSeen] = useState(p.name);
  if (p.name !== seen) {
    setSeen(p.name);
    setValue(p.name);
  }
  const commit = async () => {
    const name = value.trim();
    if (!name || name === p.name) return setValue(p.name);
    try {
      onSaved(await updatePosition(p.id, p.version, { name }));
      toast.success('Nomi saqlandi');
    } catch (e) {
      toast.error(fieldErrors(e).name ?? (e as Error).message);
      setValue(p.name);
    }
  };
  return <Input value={value} onChange={(e) => setValue(e.target.value)} onBlur={commit} onKeyDown={(e) => e.key === 'Enter' && (e.currentTarget as HTMLInputElement).blur()} className="h-8" />;
}

export function PositionsManager({ positions, onChange }: { positions: Position[]; onChange: (next: Position[]) => void }) {
  const [name, setName] = useState('');
  const [management, setManagement] = useState(false);
  const [busy, setBusy] = useState(false);

  const replace = (p: Position) => onChange(positions.map((x) => (x.id === p.id ? { ...p, employees: x.employees } : x)));
  const toggle = async (p: Position, changes: Partial<Pick<Position, 'isActive' | 'isManagement'>>) => {
    try {
      replace(await updatePosition(p.id, p.version, changes));
    } catch (e) {
      toast.error((e as Error).message);
    }
  };
  const add = async () => {
    if (!name.trim()) return;
    setBusy(true);
    try {
      const p = await createPosition({ name: name.trim(), isManagement: management });
      onChange([...positions, { ...p, employees: 0 }]);
      setName('');
      setManagement(false);
      toast.success(`«${p.name}» qo'shildi`);
    } catch (e) {
      toast.error(fieldErrors(e).name ?? (e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const columns: Column<Position>[] = [
    { key: 'name', header: 'Lavozim', cell: (p) => <NameCell p={p} onSaved={replace} />, sort: (p) => p.name, exportValue: (p) => p.name },
    {
      key: 'mgmt',
      header: 'Boshqaruv xodimi',
      align: 'center',
      cell: (p) => <Checkbox checked={p.isManagement} onCheckedChange={(v) => toggle(p, { isManagement: v === true })} aria-label="Boshqaruv xodimi" />,
      sort: (p) => (p.isManagement ? 0 : 1),
      exportValue: (p) => (p.isManagement ? 'ha' : "yo'q"),
    },
    { key: 'employees', header: 'Xodimlar', align: 'right', cell: (p) => p.employees ?? 0, sort: (p) => p.employees ?? 0, exportValue: (p) => p.employees ?? 0 },
    {
      key: 'active',
      header: 'Faol',
      align: 'center',
      cell: (p) => <Switch checked={p.isActive} onCheckedChange={(v) => toggle(p, { isActive: v })} aria-label="Faol" />,
      sort: (p) => (p.isActive ? 0 : 1),
      exportValue: (p) => (p.isActive ? 'ha' : "yo'q"),
    },
  ];

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3 rounded-2xl border bg-card p-4 shadow-[var(--shadow-card)]">
        <Input value={name} onChange={(e) => setName(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && add()} placeholder="Yangi lavozim nomi" className="max-w-sm" />
        <label className="flex items-center gap-2 text-[14px]">
          <Checkbox checked={management} onCheckedChange={(v) => setManagement(v === true)} /> Boshqaruv xodimi
        </label>
        <Button onClick={add} disabled={busy || !name.trim()}>
          {busy ? <Loader2 className="animate-spin" /> : <Plus />} Qo&apos;shish
        </Button>
      </div>
      <DataTable
        title="Lavozimlar ro'yxati"
        description="AKMlar faqat bo'lim ro'yxatidan tanlaydi, yangi lavozim qo'sha olmaydi. Yangi lavozimni bo'limga biriktirish — admin panelda («Bo'lim lavozimlari»). Nofaol lavozim yangi xodimga tanlanmaydi."
        rows={positions}
        columns={columns}
        rowKey={(p) => String(p.id)}
        searchText={(p) => p.name}
        exportName="lavozimlar"
        initialSort={{ key: 'mgmt', dir: 'asc' }}
        pageSize={50}
      />
      <DepartmentsOverview />
    </div>
  );
}
