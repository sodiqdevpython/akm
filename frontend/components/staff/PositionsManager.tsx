'use client';

// Lavozimlar ma'lumotnomasi (faqat boshqaruvchi): qo'shish, nomini tuzatish, «boshqaruv xodimi» belgisi, faol / nofaol.
// AKMlar «Boshqa…» deb yozgan nomlar ham shu yerda paydo bo'ladi. Lavozim o'chirilmaydi — nofaol qilinadi.

import { useState } from 'react';
import { Loader2, Plus } from 'lucide-react';
import { toast } from 'sonner';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Switch } from '@/components/ui/switch';
import { Checkbox } from '@/components/ui/checkbox';
import { DataTable, type Column } from '@/components/common/DataTable';
import { createPosition, fieldErrors, updatePosition, type Position } from '@/services/staff';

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
        description="AKMlar shu ro'yxatdan tanlaydi; «Boshqa…» deb yozilgan yangi nomlar ham shu yerga tushadi. Nofaol lavozim yangi xodimga tanlanmaydi."
        rows={positions}
        columns={columns}
        rowKey={(p) => String(p.id)}
        searchText={(p) => p.name}
        exportName="lavozimlar"
        initialSort={{ key: 'mgmt', dir: 'asc' }}
        pageSize={50}
      />
    </div>
  );
}
