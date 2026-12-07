'use client';

// «Xodimlar» bo'limi (AKM, boshqaruvchi, rahbar uchun umumiy): ro'yxat + kiritish/tahrirlash, xodim kartasi (hujjatlar,
// bo'shatish), statistika (KADR ko'rsatkichlari), boshqaruvchi uchun — lavozimlar ma'lumotnomasi.
// Qamrov serverda: AKM — o'zi (viloyat AKM — tumanlari ham, faqat o'qish), boshqaruvchi va rahbar — hammasi.

import { useEffect, useMemo, useState } from 'react';
import { BarChart3, Download, FileText, ListChecks, Plus, TriangleAlert, UserRound, Users } from 'lucide-react';
import type { Organization } from '@/types';
import { cn } from '@/lib/utils';
import { fmtDate } from '@/lib/format';
import { Button } from '@/components/ui/button';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { PageHeader } from '@/components/common/PageHeader';
import { FilterTabs } from '@/components/common/FilterTabs';
import { DataTable, type Column } from '@/components/common/DataTable';
import { EmptyState, ErrorState } from '@/components/common/states';
import { TONE } from '@/components/common/badges';
import { useCurrentOrg, useOrgs, useRegions, useRole } from '@/services/hooks';
import {
  EDUCATION_LABEL,
  exportHref,
  getEmployee,
  listEmployees,
  listPositions,
  STAFF_AVAILABLE,
  type Employee,
  type EmployeeDetail,
  type Position,
} from '@/services/staff';
import { EmployeeForm } from './EmployeeForm';
import { EmployeeSheet, StatusPill } from './EmployeeSheet';
import { StaffStats } from './StaffStats';
import { PositionsManager } from './PositionsManager';

type View = 'list' | 'stats' | 'positions';
type Status = 'active' | 'dismissed' | 'all';
const ALL = 'all';

export function StaffWorkspace() {
  if (!STAFF_AVAILABLE) {
    return (
      <div className="space-y-6">
        <PageHeader title="Xodimlar" />
        <EmptyState icon={<Users />} title="Bu bo'lim faqat server rejimida ishlaydi" description="Xodimlar ma'lumotlari serverda saqlanadi — tizimga server orqali kiring." />
      </div>
    );
  }
  return <Workspace />;
}

function Workspace() {
  const role = useRole();
  const own = useCurrentOrg();
  const orgs = useOrgs();
  const regions = useRegions();
  const isManager = role === 'manager';
  const wide = role === 'manager' || role === 'leader';

  const visibleOrgs = useMemo<Organization[]>(() => {
    const active = orgs.filter((o) => o.status === 'active');
    const list = wide ? active : own ? active.filter((o) => o.id === own.id || o.parentId === own.id) : [];
    return list.sort((a, b) => a.shortName.localeCompare(b.shortName, 'uz'));
  }, [orgs, own, wide]);
  const multiOrg = wide || visibleOrgs.length > 1;

  const [view, setView] = useState<View>('list');
  const [status, setStatus] = useState<Status>('active');
  const [regionId, setRegionId] = useState(ALL);
  const [orgId, setOrgId] = useState(ALL);
  const [rows, setRows] = useState<Employee[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [reload, setReload] = useState(0);
  const [positions, setPositions] = useState<Position[]>([]);
  const [openId, setOpenId] = useState<number | null>(null);
  const [form, setForm] = useState<{ employee: EmployeeDetail | null } | null>(null);

  const filters = useMemo(
    () => ({ status, regionId: regionId === ALL ? undefined : regionId, orgId: orgId === ALL ? undefined : orgId }),
    [status, regionId, orgId],
  );

  useEffect(() => {
    let alive = true;
    listEmployees(filters)
      .then((r) => alive && (setRows(r), setError(null)))
      .catch((e) => alive && setError((e as Error).message));
    return () => {
      alive = false;
    };
  }, [filters, reload]);

  useEffect(() => {
    let alive = true;
    listPositions(isManager)
      .then((p) => alive && setPositions(p))
      .catch(() => undefined);
    return () => {
      alive = false;
    };
  }, [isManager, reload]);

  const orgChoices = regionId === ALL ? visibleOrgs : visibleOrgs.filter((o) => o.regionId === regionId);
  const canCreate = role === 'manager' || (role === 'akm' && own !== null);
  const statsOrg = orgId !== ALL ? orgId : !multiOrg && own ? own.id : undefined;
  const editableOrg = role === 'akm' && own && (statsOrg === own.id || !multiOrg) ? own.id : isManager && statsOrg ? statsOrg : null;

  const saved = (e: EmployeeDetail) => {
    setReload((x) => x + 1);
    setOpenId(e.id);
  };
  const openEdit = async (e: EmployeeDetail | Employee) => {
    const detail = 'canEdit' in e ? (e as EmployeeDetail) : await getEmployee(e.id);
    setForm({ employee: detail });
  };

  const columns: Column<Employee>[] = [
    {
      key: 'name',
      header: 'F.I.Sh.',
      cell: (r) => (
        <div className="flex min-w-0 items-center gap-3">
          <span className={cn('flex size-8 shrink-0 items-center justify-center rounded-full', r.gender === 'female' ? TONE.rose : TONE.sky)}>
            <UserRound className="size-4" />
          </span>
          <div className="min-w-0">
            <div className="truncate font-medium">{r.fullName}</div>
            <div className="truncate text-[12px] text-muted-foreground">{r.phone || `${r.age ?? '—'} yosh`}</div>
          </div>
        </div>
      ),
      sort: (r) => r.fullName,
      exportValue: (r) => r.fullName,
    },
    ...(multiOrg
      ? [{ key: 'org', header: 'Tashkilot', cell: (r: Employee) => r.orgName, sort: (r: Employee) => r.orgName ?? '', exportValue: (r: Employee) => r.orgName ?? '', hideBelow: 'md' as const }]
      : []),
    {
      key: 'position',
      header: 'Lavozimi',
      cell: (r) => (
        <span className="inline-flex items-center gap-1.5">
          {r.positionName}
          {r.isManagement && <span className={cn('rounded-full px-1.5 text-[11px] font-medium', TONE.violet)}>boshqaruv</span>}
        </span>
      ),
      sort: (r) => r.positionName ?? '',
      exportValue: (r) => r.positionName ?? '',
    },
    {
      key: 'department',
      header: "Bo'limi",
      cell: (r) => <span className="line-clamp-2 text-[13px] text-muted-foreground">{r.departmentName ?? '—'}</span>,
      sort: (r) => r.departmentName ?? '',
      exportValue: (r) => r.departmentName ?? '',
      hideBelow: 'lg',
    },
    { key: 'age', header: 'Yoshi', align: 'right', cell: (r) => r.age ?? '—', sort: (r) => r.age ?? 0, exportValue: (r) => r.age, hideBelow: 'lg' },
    { key: 'education', header: "Ma'lumoti", cell: (r) => EDUCATION_LABEL[r.education], sort: (r) => r.education, exportValue: (r) => EDUCATION_LABEL[r.education], hideBelow: 'xl' },
    { key: 'hired', header: 'Ishga kirgan', cell: (r) => fmtDate(r.hiredAt), sort: (r) => r.hiredAt, exportValue: (r) => r.hiredAt, hideBelow: 'md' },
    { key: 'exp', header: 'Staj', align: 'right', cell: (r) => (r.experienceYears === null ? '—' : `${r.experienceYears} y.`), sort: (r) => r.experienceYears ?? 0, exportValue: (r) => r.experienceYears, hideBelow: 'lg' },
    {
      key: 'docs',
      header: 'Hujjat',
      align: 'center',
      cell: (r) => (
        <span className="inline-flex items-center gap-1.5 text-[13px]">
          {r.documentCount ? (
            <span className="inline-flex items-center gap-1">
              <FileText className="size-3.5" /> {r.documentCount}
            </span>
          ) : (
            <span className="text-muted-foreground">—</span>
          )}
          {!r.hasObjective && (
            <span title="Obyektivka biriktirilmagan" aria-label="Obyektivka biriktirilmagan" className="text-[var(--tone-amber-fg)]">
              <TriangleAlert className="size-3.5" />
            </span>
          )}
        </span>
      ),
      sort: (r) => r.documentCount,
      exportValue: (r) => r.documentCount,
      hideBelow: 'sm',
    },
    { key: 'status', header: 'Holati', cell: (r) => <StatusPill status={r.status} />, sort: (r) => r.status, exportValue: (r) => (r.status === 'active' ? 'ishlayapti' : "bo'shatilgan") },
  ];

  const filtersBar = (
    <div className="flex flex-wrap items-center gap-2.5">
      {wide && (
        <Select value={regionId} onValueChange={(v) => (setRegionId(v), setOrgId(ALL))}>
          <SelectTrigger className="w-[190px]">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value={ALL}>Barcha hududlar</SelectItem>
            {regions.map((r) => (
              <SelectItem key={r.id} value={r.id}>
                {r.shortName}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      )}
      {multiOrg && (
        <Select value={orgId} onValueChange={setOrgId}>
          <SelectTrigger className="w-[230px]">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value={ALL}>Barcha tashkilotlar</SelectItem>
            {orgChoices.map((o) => (
              <SelectItem key={o.id} value={o.id}>
                {o.shortName}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      )}
    </div>
  );

  return (
    <div className="space-y-6">
      <PageHeader
        title="Xodimlar"
        description={
          role === 'akm'
            ? "Tashkilotingiz xodimlari: kiritilgan ma'lumot darhol amalda, hisobot so'rovi kerak emas."
            : "AKMlar kiritgan xodimlar ma'lumotlari — istalgan paytda, so'rovsiz."
        }
        actions={
          <>
            <Button variant="outline" asChild>
              <a href={exportHref(filters)}>
                <Download /> Excel
              </a>
            </Button>
            {canCreate && (
              <Button onClick={() => setForm({ employee: null })}>
                <Plus /> Xodim qo&apos;shish
              </Button>
            )}
          </>
        }
      />

      <FilterTabs<View>
        label="Bo'lim"
        variant="line"
        value={view}
        onValueChange={setView}
        options={[
          { value: 'list', label: (<span className="inline-flex items-center gap-1.5"><Users className="size-4" /> Ro&apos;yxat</span>) },
          { value: 'stats', label: (<span className="inline-flex items-center gap-1.5"><BarChart3 className="size-4" /> Statistika</span>) },
          ...(isManager ? [{ value: 'positions' as const, label: (<span className="inline-flex items-center gap-1.5"><ListChecks className="size-4" /> Lavozimlar</span>) }] : []),
        ]}
      />

      {view === 'list' && (
        <>
          {error ? (
            <ErrorState description={error} onRetry={() => setReload((x) => x + 1)} />
          ) : (
            <DataTable
              title="Xodimlar ro'yxati"
              description={rows ? `${rows.length} ta xodim` : undefined}
              toolbar={
                <div className="flex flex-wrap items-center gap-2.5">
                  <FilterTabs<Status>
                    label="Holati"
                    value={status}
                    onValueChange={setStatus}
                    options={[
                      { value: 'active', label: 'Ishlayotganlar' },
                      { value: 'dismissed', label: "Bo'shatilganlar" },
                      { value: 'all', label: 'Hammasi' },
                    ]}
                  />
                  {filtersBar}
                </div>
              }
              rows={rows ?? []}
              loading={rows === null}
              columns={columns}
              rowKey={(r) => String(r.id)}
              searchText={(r) => `${r.fullName} ${r.positionName ?? ''} ${r.departmentName ?? ''} ${r.orgName ?? ''} ${r.phone}`}
              searchPlaceholder="F.I.Sh., lavozim, bo'lim…"
              onRowClick={(r) => setOpenId(r.id)}
              rowLabel={(r) => r.fullName}
              exportName="xodimlar"
              pageSize={25}
              emptyTitle={status === 'dismissed' ? "Bo'shatilgan xodim yo'q" : 'Xodimlar hali kiritilmagan'}
              emptyDescription={canCreate ? "«Xodim qo'shish» tugmasi bilan har bir xodimni kiriting." : undefined}
            />
          )}
        </>
      )}

      {view === 'stats' && (
        <>
          {multiOrg && filtersBar}
          <StaffStats
            orgId={statsOrg}
            regionId={regionId === ALL ? undefined : regionId}
            editableOrgId={editableOrg}
            multiOrg={multiOrg && orgId === ALL}
            onOpenOrg={(id) => {
              setOrgId(id);
              setView('list');
            }}
          />
        </>
      )}

      {view === 'positions' && isManager && <PositionsManager positions={positions} onChange={setPositions} />}

      {form && (
        <EmployeeForm
          key={form.employee?.id ?? 'new'}
          open
          onOpenChange={(o) => !o && setForm(null)}
          employee={form.employee}
          orgs={isManager ? visibleOrgs : []}
          defaultOrgId={orgId !== ALL ? orgId : ''}
          onSaved={saved}
        />
      )}

      <EmployeeSheet
        employeeId={openId}
        onOpenChange={(o) => !o && setOpenId(null)}
        onEdit={(e) => openEdit(e)}
        onChanged={() => setReload((x) => x + 1)}
      />
    </div>
  );
}
