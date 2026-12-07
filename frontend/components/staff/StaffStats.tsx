'use client';

// Xodimlar statistikasi — «Модуллар.docx» KADR bo'limi ko'rsatkichlari, so'rovsiz (kiritilgan ma'lumotdan).

import { useEffect, useState, type ReactNode } from 'react';
import { Briefcase, Check, Loader2, Pencil, UserMinus, UserPlus, Users } from 'lucide-react';
import { toast } from 'sonner';
import { fmtDateTime, fmtNum } from '@/lib/format';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Section } from '@/components/common/PageHeader';
import { KpiCard } from '@/components/common/KpiCard';
import { Bar } from '@/components/common/visual';
import { DataTable, type Column } from '@/components/common/DataTable';
import { ErrorState, PageSkeleton } from '@/components/common/states';
import { DISMISSAL_LABEL, EDUCATION_LABEL, GENDER_LABEL, getStats, setUnits, type DismissalReason, type Education, type Gender, type OrgStaffRow, type StaffStats as Stats } from '@/services/staff';

const AGE_LABEL: Record<string, string> = { under18: '18 yoshgacha', '18-30': '18–30 yosh', '31-50': '31–50 yosh', '51-59': '51–59 yosh', '60+': '60 yosh va undan katta' };
const EXP_LABEL: Record<string, string> = { lt1: '1 yilgacha', '1-5': '1–5 yil', '5-10': '5–10 yil', '10+': '10 yildan ortiq' };
const n = (v: number | null | undefined) => (v === null || v === undefined ? '—' : fmtNum(v, 2).replace(/[.,]00$/, ''));

function Breakdown({ title, rows, total }: { title: string; rows: [string, number][]; total: number }) {
  return (
    <Section title={title}>
      <ul className="space-y-3 p-5">
        {rows.map(([label, value]) => (
          <li key={label} className="space-y-1">
            <div className="flex items-baseline justify-between gap-3 text-[14px]">
              <span className="min-w-0 truncate" title={label}>{label}</span>
              <span className="tabular font-medium">
                {value}
                <span className="ml-1.5 text-[12px] font-normal text-muted-foreground">{total ? Math.round((value / total) * 100) : 0}%</span>
              </span>
            </div>
            <Bar value={total ? value / total : 0} />
          </li>
        ))}
      </ul>
    </Section>
  );
}

export function StaffStats({
  orgId,
  regionId,
  editableOrgId,
  multiOrg,
  onOpenOrg,
}: {
  orgId?: string;
  regionId?: string;
  /** shtat birligini shu foydalanuvchi o'zgartira oladigan tashkilot (bitta tashkilot ko'rinishida) */
  editableOrgId?: string | null;
  multiOrg: boolean;
  onOpenOrg?: (orgId: string) => void;
}) {
  const year = new Date().getFullYear();
  const [dateFrom, setDateFrom] = useState(`${year}-01-01`);
  const [dateTo, setDateTo] = useState(new Date().toLocaleDateString('sv-SE'));
  const [data, setData] = useState<Stats | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [reload, setReload] = useState(0);
  const [units, setUnitsValue] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    let alive = true;
    getStats({ orgId, regionId, dateFrom, dateTo })
      .then((d) => alive && (setData(d), setError(null)))
      .catch((e) => alive && setError((e as Error).message));
    return () => {
      alive = false;
    };
  }, [orgId, regionId, dateFrom, dateTo, reload]);

  if (error) return <ErrorState description={error} onRetry={() => setReload((x) => x + 1)} />;
  if (!data) return <PageSkeleton rows={2} />;

  const s = data.summary;
  const total = s.activeCount;
  const saveUnits = async () => {
    if (!editableOrgId || units === null) return;
    setSaving(true);
    try {
      await setUnits(editableOrgId, Number(units.replace(',', '.')));
      toast.success('Shtat birligi saqlandi');
      setUnitsValue(null);
      setReload((x) => x + 1);
    } catch (e) {
      toast.error((e as Error).message);
    } finally {
      setSaving(false);
    }
  };

  const orgColumns: Column<OrgStaffRow>[] = [
    { key: 'name', header: 'Tashkilot', cell: (r) => <span className="font-medium">{r.shortName}</span>, sort: (r) => r.shortName, exportValue: (r) => r.name },
    { key: 'region', header: 'Hudud', cell: (r) => r.regionName, sort: (r) => r.regionName, hideBelow: 'md', exportValue: (r) => r.regionName },
    { key: 'units', header: 'Shtat', align: 'right', cell: (r) => n(r.approvedUnits), sort: (r) => r.approvedUnits ?? -1, exportValue: (r) => r.approvedUnits },
    { key: 'active', header: 'Ishlayapti', align: 'right', cell: (r) => r.activeCount, sort: (r) => r.activeCount, exportValue: (r) => r.activeCount },
    { key: 'vacancy', header: 'Vakant', align: 'right', cell: (r) => n(r.vacancy), sort: (r) => r.vacancy ?? -1, exportValue: (r) => r.vacancy },
    { key: 'hired', header: 'Qabul', align: 'right', cell: (r) => r.hired, sort: (r) => r.hired, hideBelow: 'sm', exportValue: (r) => r.hired },
    { key: 'dismissed', header: "Bo'shagan", align: 'right', cell: (r) => r.dismissed, sort: (r) => r.dismissed, hideBelow: 'sm', exportValue: (r) => r.dismissed },
    {
      key: 'updated',
      header: "Oxirgi o'zgarish",
      cell: (r) => (r.lastUpdatedAt ? fmtDateTime(r.lastUpdatedAt) : <span className="text-muted-foreground">kiritilmagan</span>),
      sort: (r) => r.lastUpdatedAt ?? '',
      hideBelow: 'lg',
      exportValue: (r) => r.lastUpdatedAt ?? '',
    },
  ];

  const tiles: ReactNode = (
    <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
      <KpiCard
        label="Ishlayotgan xodimlar"
        value={total}
        sub={`${n(s.occupiedUnits)} stavka band${s.approvedUnits !== null ? ` · shtat ${n(s.approvedUnits)}` : ''}`}
        icon={<Users />}
        accent="blue"
      />
      <KpiCard
        label="Vakant o'rinlar"
        value={n(s.vacancy)}
        sub={multiOrg ? `${s.orgsWithUnits} / ${s.orgsTotal} tashkilot shtatni kiritgan` : s.approvedUnits === null ? 'Shtat birligi kiritilmagan' : 'shtat − band stavka'}
        icon={<Briefcase />}
        accent={s.vacancy && s.vacancy > 0 ? 'amber' : 'green'}
      />
      <KpiCard label="Ishga qabul qilingan" value={s.hired} sub="tanlangan davrda" icon={<UserPlus />} accent="green" />
      <KpiCard
        label="Ishdan bo'shagan"
        value={s.dismissed}
        sub={s.turnoverRate === null ? 'tanlangan davrda' : `qo'nimsizlik: ${s.turnoverRate}%`}
        icon={<UserMinus />}
        accent={s.dismissed ? 'rose' : 'slate'}
      />
    </div>
  );

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end gap-3">
        <div className="space-y-1.5">
          <Label>Kadrlar oqimi davri: dan</Label>
          <Input type="date" value={dateFrom} onChange={(e) => e.target.value && setDateFrom(e.target.value)} className="w-[170px]" />
        </div>
        <div className="space-y-1.5">
          <Label>gacha</Label>
          <Input type="date" value={dateTo} onChange={(e) => e.target.value && setDateTo(e.target.value)} className="w-[170px]" />
        </div>
        {editableOrgId && !multiOrg && (
          <div className="ml-auto flex items-end gap-2">
            {units === null ? (
              <Button variant="outline" onClick={() => setUnitsValue(s.approvedUnits === null ? '' : String(s.approvedUnits))}>
                <Pencil /> Tasdiqlangan shtat birligi: {n(s.approvedUnits)}
              </Button>
            ) : (
              <>
                <div className="space-y-1.5">
                  <Label>Tasdiqlangan shtat birligi</Label>
                  <Input autoFocus inputMode="decimal" value={units} onChange={(e) => setUnitsValue(e.target.value)} className="w-[140px]" />
                </div>
                <Button onClick={saveUnits} disabled={saving || units.trim() === '' || Number.isNaN(Number(units.replace(',', '.')))}>
                  {saving ? <Loader2 className="animate-spin" /> : <Check />} Saqlash
                </Button>
                <Button variant="ghost" onClick={() => setUnitsValue(null)}>
                  Bekor
                </Button>
              </>
            )}
          </div>
        )}
      </div>

      {tiles}

      {total === 0 && !multiOrg ? null : (
        <div className="grid gap-5 lg:grid-cols-2 xl:grid-cols-3">
          <Breakdown title="Jinsi" total={total} rows={(Object.keys(GENDER_LABEL) as Gender[]).map((g) => [GENDER_LABEL[g], data.gender[g] ?? 0])} />
          <Breakdown title="Ma'lumoti" total={total} rows={(Object.keys(EDUCATION_LABEL) as Education[]).map((e) => [EDUCATION_LABEL[e], data.education[e] ?? 0])} />
          <Breakdown title="Yoshi" total={total} rows={Object.entries(data.age).filter(([k, v]) => k !== 'under18' || v > 0).map(([k, v]) => [AGE_LABEL[k] ?? k, v])} />
          <Breakdown
            title={`Ish staji${data.averageExperience !== null ? ` · o'rtacha ${data.averageExperience} yil` : ''}`}
            total={total}
            rows={Object.entries(data.experience).map(([k, v]) => [EXP_LABEL[k] ?? k, v])}
          />
          <Breakdown
            title="Malaka oshirish"
            total={total}
            rows={[
              ["Kursni tugatgan (so'nggi 3 yilda)", data.training.courseRecent],
              ['3 yildan ortiq tugatmagan', data.training.courseOverdue],
              ['Seminarlarda qatnashgan', data.training.seminars],
              ['Vebinarlarda qatnashgan', data.training.webinars],
              ['Sertifikat olgan', data.training.certificates],
            ]}
          />
          <Breakdown
            title="Raqamli ko'nikmalar"
            total={total}
            rows={[
              ['Kutubxona tizimlari', data.skills.librarySystems],
              ['Excel', data.skills.excel],
              ['Elektron resurslar', data.skills.eResources],
              ['Ijtimoiy media', data.skills.socialMedia],
            ]}
          />
          <Breakdown title={`Boshqaruv xodimlari · ${data.management}`} total={data.management} rows={data.positions.filter((p) => p.isManagement).map((p) => [p.name, p.count])} />
          <Breakdown
            title="Bo'limlar"
            total={total}
            rows={data.departments.slice(0, 16).map((d) => [d.name ?? "Bo'lim ko'rsatilmagan", d.count])}
          />
          <Breakdown title="Lavozimlar" total={total} rows={data.positions.filter((p) => !p.isManagement).slice(0, 12).map((p) => [p.name, p.count])} />
          <Breakdown
            title={`Ishdan bo'shatish sabablari · ${s.dismissed}`}
            total={s.dismissed}
            rows={(Object.keys(DISMISSAL_LABEL) as DismissalReason[]).map((r) => [DISMISSAL_LABEL[r], data.dismissalReasons[r] ?? 0])}
          />
        </div>
      )}

      {multiOrg && (
        <DataTable
          title="Tashkilotlar kesimida"
          description="Xodimi kiritilmagan tashkilotlar ham ko'rsatiladi"
          rows={data.byOrg}
          columns={orgColumns}
          rowKey={(r) => String(r.orgId)}
          searchText={(r) => `${r.name} ${r.shortName} ${r.regionName}`}
          exportName="xodimlar-tashkilotlar"
          initialSort={{ key: 'active', dir: 'desc' }}
          onRowClick={onOpenOrg ? (r) => onOpenOrg(String(r.orgId)) : undefined}
        />
      )}
    </div>
  );
}
