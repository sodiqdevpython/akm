'use client';

// Xodim kiritish / tahrirlash oynasi. Avval bo'lim (ro'yxat tashkilot darajasiga qarab: viloyat yoki tuman AKM), so'ng
// shu bo'limdagi lavozim — faqat ro'yxatdan (yangi lavozimni boshqaruvchi qo'shadi).
// Yangi xodimda ishga qabul buyrug'i va obyektivka alohida-alohida biriktiriladi (obyektivka majburiy).

import { useEffect, useState, type ReactNode } from 'react';
import { Loader2, Paperclip, Save, X } from 'lucide-react';
import { toast } from 'sonner';
import type { Organization } from '@/types';
import { cn } from '@/lib/utils';
import { checkAnyFile } from '@/lib/fileCheck';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Checkbox } from '@/components/ui/checkbox';
import { Textarea } from '@/components/ui/textarea';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import {
  createEmployee,
  EDUCATION_LABEL,
  fieldErrors,
  GENDER_LABEL,
  listDepartments,
  updateEmployee,
  uploadDocument,
  type Department,
  type Education,
  type EmployeeDetail,
  type EmployeeInput,
  type Gender,
  type Skills,
} from '@/services/staff';

const RATES = ['1', '0.75', '0.5', '0.25'];
type UploadKind = 'hire_order' | 'objective';
const ANY_FILE = 'Word, PDF, rasm — istalgan tur (dastur fayllaridan tashqari)';
const UPLOADS: { kind: UploadKind; title: string; hint: string; required: boolean }[] = [
  { kind: 'objective', title: 'Obyektivka', hint: `${ANY_FILE}; majburiy`, required: true },
  { kind: 'hire_order', title: "Ishga qabul qilish buyrug'i", hint: `${ANY_FILE}; bir nechta bo'lishi mumkin`, required: false },
];
const SKILL_LABEL: Record<keyof Skills, string> = {
  librarySystems: 'Avtomatlashtirilgan kutubxona tizimlarida ishlay oladi',
  excel: "Excel'da ishlay oladi",
  eResources: 'Elektron resurslar bilan ishlay oladi',
  socialMedia: "Ijtimoiy media ko'nikmalari bor",
};

interface FormState {
  orgId: string;
  fullName: string;
  birthDate: string;
  gender: Gender | '';
  departmentId: string;
  positionId: string;
  education: Education | '';
  rate: string;
  hiredAt: string;
  priorExperienceYears: string;
  phone: string;
  lastCourseAt: string;
  seminars: boolean;
  webinars: boolean;
  certificates: boolean;
  skills: Skills;
  note: string;
}

function initial(employee: EmployeeDetail | null, orgId: string): FormState {
  return {
    orgId: employee ? String(employee.orgId) : orgId,
    fullName: employee?.fullName ?? '',
    birthDate: employee?.birthDate ?? '',
    gender: employee?.gender ?? '',
    departmentId: employee?.departmentId ? String(employee.departmentId) : '',
    positionId: employee ? String(employee.positionId) : '',
    education: employee?.education ?? '',
    rate: employee ? String(employee.rate) : '1',
    hiredAt: employee?.hiredAt ?? '',
    priorExperienceYears: employee ? String(employee.priorExperienceYears ?? 0) : '0',
    phone: employee?.phone ?? '',
    lastCourseAt: employee?.training.lastCourseAt ?? '',
    seminars: employee?.training.seminars ?? false,
    webinars: employee?.training.webinars ?? false,
    certificates: employee?.training.certificates ?? false,
    skills: employee?.skills ?? { librarySystems: false, excel: false, eResources: false, socialMedia: false },
    note: employee?.note ?? '',
  };
}

function Field({ label, error, children, className, hint }: { label: string; error?: string; children: ReactNode; className?: string; hint?: string }) {
  return (
    <div className={cn('space-y-1.5', className)}>
      <Label>{label}</Label>
      {children}
      {error ? <div className="text-[12px] text-destructive">{error}</div> : hint ? <div className="text-[12px] text-muted-foreground">{hint}</div> : null}
    </div>
  );
}

export function EmployeeForm({
  open,
  onOpenChange,
  employee,
  orgs,
  defaultOrgId,
  onSaved,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  /** null — yangi xodim */
  employee: EmployeeDetail | null;
  /** boshqaruvchi uchun: tashkilot tanlash (AKM uchun bo'sh — o'z tashkiloti) */
  orgs: Organization[];
  defaultOrgId: string;
  onSaved: (saved: EmployeeDetail) => void;
}) {
  const [f, setF] = useState<FormState>(() => initial(employee, defaultOrgId));
  const [files, setFiles] = useState<Record<UploadKind, File[]>>({ hire_order: [], objective: [] });
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const set = <K extends keyof FormState>(key: K, value: FormState[K]) => setF((s) => ({ ...s, [key]: value }));
  const editing = employee !== null;

  // Bo'limlar ro'yxati tashkilot darajasiga qarab: tahrirda — xodim tashkiloti, boshqaruvchida — tanlangan tashkilot,
  // AKMda — o'z tashkiloti (server o'zi aniqlaydi).
  const deptKey = editing ? String(employee.orgId) : orgs.length ? f.orgId : 'own';
  const [loaded, setLoaded] = useState<{ key: string; list: Department[] } | null>(null);
  const [deptError, setDeptError] = useState<string | null>(null);
  useEffect(() => {
    if (!deptKey) return;
    let alive = true;
    listDepartments(deptKey === 'own' ? {} : { orgId: deptKey })
      .then((list) => alive && (setLoaded({ key: deptKey, list }), setDeptError(null)))
      .catch((e) => alive && setDeptError((e as Error).message));
    return () => {
      alive = false;
    };
  }, [deptKey]);
  const fetched = loaded?.key === deptKey ? loaded.list : null;
  // tahrirda: nofaol bo'lib qolgan joriy bo'lim ham ko'rinib tursin
  const departments: Department[] | null =
    fetched && editing && employee.departmentId && !fetched.some((d) => d.id === employee.departmentId)
      ? [
          ...fetched,
          {
            id: employee.departmentId,
            name: employee.departmentName ?? "Joriy bo'lim",
            path: employee.departmentName ?? '',
            level: 'district',
            parentId: null,
            order: 9999,
            isActive: false,
            positions: [{ id: employee.positionId, name: employee.positionName ?? '', isManagement: employee.isManagement }],
          },
        ]
      : fetched;
  const department = departments?.find((d) => String(d.id) === f.departmentId) ?? null;
  const deptPositions = department ? [...department.positions] : [];
  if (department && editing && String(employee.departmentId) === f.departmentId && !deptPositions.some((p) => p.id === employee.positionId)) {
    deptPositions.push({ id: employee.positionId, name: employee.positionName ?? '', isManagement: employee.isManagement });
  }
  const pickDepartment = (value: string) =>
    setF((s) => {
      const next = departments?.find((d) => String(d.id) === value);
      const keep = next?.positions.some((p) => String(p.id) === s.positionId) ?? false;
      return { ...s, departmentId: value, positionId: keep ? s.positionId : '' };
    });

  const pickFiles = async (kind: UploadKind, list: FileList | null) => {
    const picked = Array.from(list ?? []);
    const good: File[] = [];
    for (const file of picked) {
      const problem = await checkAnyFile(file);
      if (problem) toast.error(problem);
      else good.push(file);
    }
    setFiles((cur) => ({ ...cur, [kind]: [...cur[kind], ...good] }));
    if (good.length) setErrors((cur) => ({ ...cur, [kind]: '' }));
  };

  const body = (): EmployeeInput => {
    const input: EmployeeInput = {
      fullName: f.fullName.trim(),
      birthDate: f.birthDate,
      gender: f.gender as Gender,
      education: f.education as Education,
      rate: Number(f.rate),
      hiredAt: f.hiredAt,
      priorExperienceYears: Number(f.priorExperienceYears || 0),
      phone: f.phone.trim(),
      training: { lastCourseAt: f.lastCourseAt || null, seminars: f.seminars, webinars: f.webinars, certificates: f.certificates },
      skills: f.skills,
      note: f.note.trim(),
    };
    input.departmentId = f.departmentId ? Number(f.departmentId) : null;
    input.positionId = f.positionId ? Number(f.positionId) : null;
    if (!editing && orgs.length) input.orgId = Number(f.orgId);
    return input;
  };

  const localErrors = (): Record<string, string> => {
    const e: Record<string, string> = {};
    if (!editing && orgs.length && !f.orgId) e.orgId = 'Tashkilotni tanlang';
    if (!f.fullName.trim()) e.fullName = 'F.I.Sh. ni kiriting';
    if (!f.birthDate) e.birthDate = "Tug'ilgan sanani kiriting";
    if (!f.gender) e.gender = 'Jinsini tanlang';
    if (!f.departmentId) e.departmentId = "Bo'limni tanlang";
    if (!f.positionId) e.positionId = 'Lavozimni tanlang';
    if (!f.education) e.education = "Ma'lumotini tanlang";
    if (!f.hiredAt) e.hiredAt = 'Ishga qabul qilingan sanani kiriting';
    if (!editing && files.objective.length === 0) e.objective = 'Obyektivkani biriktiring';
    return e;
  };

  const save = async () => {
    const local = localErrors();
    setErrors(local);
    if (Object.keys(local).length) return;
    setBusy(true);
    try {
      let saved = editing ? await updateEmployee(employee.id, employee.version, body()) : await createEmployee(body());
      let failed = 0;
      const queue = UPLOADS.flatMap(({ kind }) => files[kind].map((file) => ({ kind, file })));
      for (const { kind, file } of queue) {
        try {
          await uploadDocument(saved.id, file, { kind });
        } catch (e) {
          failed++;
          toast.error(`«${file.name}»: ${(e as Error).message}`);
        }
      }
      if (queue.length) saved = { ...saved, documentCount: saved.documentCount + queue.length - failed };
      toast.success(editing ? "O'zgarishlar saqlandi" : `${saved.fullName} qo'shildi`);
      onSaved(saved);
      onOpenChange(false);
    } catch (e) {
      const fe = fieldErrors(e);
      setErrors(fe);
      toast.error(Object.keys(fe).length ? "Ma'lumotlarni tekshiring" : (e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Dialog open={open} onOpenChange={(o) => !busy && onOpenChange(o)}>
      <DialogContent className="max-h-[92vh] overflow-y-auto sm:max-w-3xl">
        <DialogHeader>
          <DialogTitle>{editing ? 'Xodim maʼlumotlarini tahrirlash' : 'Yangi xodim'}</DialogTitle>
          <DialogDescription>
            Kiritilgan ma&apos;lumot darhol saqlanadi va tasdiq talab qilmaydi — to&apos;g&apos;riligi uchun kirituvchi javobgar. Xato bo&apos;lsa, keyin tahrirlab tuzatish mumkin.
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-6">
          <section className="grid gap-4 sm:grid-cols-2">
            {!editing && orgs.length > 0 && (
              <Field label="Tashkilot" error={errors.orgId} className="sm:col-span-2">
                <Select value={f.orgId} onValueChange={(v) => setF((s) => ({ ...s, orgId: v, departmentId: '', positionId: '' }))}>
                  <SelectTrigger className="w-full">
                    <SelectValue placeholder="Tashkilotni tanlang" />
                  </SelectTrigger>
                  <SelectContent>
                    {orgs.map((o) => (
                      <SelectItem key={o.id} value={o.id}>
                        {o.shortName}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </Field>
            )}
            <Field label="F.I.Sh." error={errors.fullName} className="sm:col-span-2">
              <Input value={f.fullName} onChange={(e) => set('fullName', e.target.value)} placeholder="Familiya Ism Otasining ismi" autoFocus />
            </Field>
            <Field label="Tug'ilgan sana" error={errors.birthDate}>
              <Input type="date" value={f.birthDate} onChange={(e) => set('birthDate', e.target.value)} />
            </Field>
            <Field label="Jinsi" error={errors.gender}>
              <Select value={f.gender} onValueChange={(v) => set('gender', v as Gender)}>
                <SelectTrigger className="w-full">
                  <SelectValue placeholder="Tanlang" />
                </SelectTrigger>
                <SelectContent>
                  {(Object.keys(GENDER_LABEL) as Gender[]).map((g) => (
                    <SelectItem key={g} value={g}>
                      {GENDER_LABEL[g]}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </Field>
            <Field
              label="Bo'limi"
              error={errors.departmentId ?? deptError ?? undefined}
              hint={!deptKey ? 'Avval tashkilotni tanlang' : "Bo'limlar tashkilot darajasiga qarab (viloyat yoki tuman AKM)"}
              className="sm:col-span-2"
            >
              <Select value={f.departmentId} onValueChange={pickDepartment} disabled={!deptKey || !departments}>
                <SelectTrigger className="w-full">
                  <SelectValue placeholder={!deptKey ? 'Tashkilot tanlanmagan' : departments ? "Bo'limni tanlang" : 'Yuklanmoqda…'} />
                </SelectTrigger>
                <SelectContent>
                  {(departments ?? []).map((d) => (
                    <SelectItem key={d.id} value={String(d.id)} className={cn(d.parentId !== null && 'pl-7 text-[13px]')}>
                      {d.parentId !== null ? `↳ ${d.name}` : d.name}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </Field>
            <Field label="Lavozimi" error={errors.positionId} hint={department ? undefined : "Avval bo'limni tanlang"}>
              <Select value={f.positionId} onValueChange={(v) => set('positionId', v)} disabled={!department}>
                <SelectTrigger className="w-full">
                  <SelectValue placeholder="Bo'limdagi lavozimlardan tanlang" />
                </SelectTrigger>
                <SelectContent>
                  {deptPositions.map((p) => (
                    <SelectItem key={p.id} value={String(p.id)}>
                      {p.name}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </Field>
            <Field label="Stavka" error={errors.rate}>
              <Select value={f.rate} onValueChange={(v) => set('rate', v)}>
                <SelectTrigger className="w-full">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {[...new Set([...RATES, f.rate])].map((r) => (
                    <SelectItem key={r} value={r}>
                      {r === '1' ? "1 (to'liq)" : r}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </Field>
            <Field label="Ma'lumoti" error={errors.education} className="sm:col-span-2">
              <Select value={f.education} onValueChange={(v) => set('education', v as Education)}>
                <SelectTrigger className="w-full">
                  <SelectValue placeholder="Tanlang" />
                </SelectTrigger>
                <SelectContent>
                  {(Object.keys(EDUCATION_LABEL) as Education[]).map((e) => (
                    <SelectItem key={e} value={e}>
                      {EDUCATION_LABEL[e]}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </Field>
            <Field label="Ishga qabul qilingan sana" error={errors.hiredAt}>
              <Input type="date" value={f.hiredAt} onChange={(e) => set('hiredAt', e.target.value)} />
            </Field>
            <Field label="Oldingi ish staji (yil)" error={errors.priorExperienceYears} hint="Shu tashkilotgacha bo'lgan staj">
              <Input type="number" min={0} max={70} step={0.5} value={f.priorExperienceYears} onChange={(e) => set('priorExperienceYears', e.target.value)} />
            </Field>
            <Field label="Telefon" error={errors.phone}>
              <Input value={f.phone} onChange={(e) => set('phone', e.target.value)} placeholder="+998 __ ___ __ __" />
            </Field>
          </section>

          <section className="space-y-3 rounded-xl border p-4">
            <div className="text-[14px] font-semibold">Malaka oshirish</div>
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="Malaka oshirish kursini tugatgan sana" error={errors.training} hint="3 yildan oshgan bo'lsa — «kurs o'tmagan» hisoblanadi">
                <Input type="date" value={f.lastCourseAt} onChange={(e) => set('lastCourseAt', e.target.value)} />
              </Field>
              <div className="space-y-2.5 pt-1">
                {(
                  [
                    ['seminars', 'Seminarlarda qatnashgan'],
                    ['webinars', 'Vebinarlarda qatnashgan'],
                    ['certificates', 'Sertifikatlar olgan'],
                  ] as const
                ).map(([key, label]) => (
                  <label key={key} className="flex cursor-pointer items-center gap-2.5 text-[14px]">
                    <Checkbox checked={f[key]} onCheckedChange={(v) => set(key, v === true)} />
                    {label}
                  </label>
                ))}
              </div>
            </div>
          </section>

          <section className="space-y-3 rounded-xl border p-4">
            <div className="text-[14px] font-semibold">Raqamli ko&apos;nikmalar</div>
            <div className="grid gap-2.5 sm:grid-cols-2">
              {(Object.keys(SKILL_LABEL) as (keyof Skills)[]).map((key) => (
                <label key={key} className="flex cursor-pointer items-center gap-2.5 text-[14px]">
                  <Checkbox checked={f.skills[key]} onCheckedChange={(v) => set('skills', { ...f.skills, [key]: v === true })} />
                  {SKILL_LABEL[key]}
                </label>
              ))}
            </div>
          </section>

          <Field label="Izoh" error={errors.note}>
            <Textarea value={f.note} onChange={(e) => set('note', e.target.value)} rows={2} placeholder="Ixtiyoriy" />
          </Field>

          {!editing && (
            <div className="grid gap-3 sm:grid-cols-2">
              {UPLOADS.map(({ kind, title, hint, required }) => (
                <section key={kind} className={cn('space-y-2 rounded-xl border border-dashed p-4', errors[kind] && 'border-destructive')}>
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div className="min-w-0">
                      <div className="text-[14px] font-semibold">
                        {title}
                        {required && <span className="text-destructive"> *</span>}
                      </div>
                      <div className="text-[12px] text-muted-foreground">{hint}</div>
                    </div>
                    <Button variant="outline" size="sm" asChild>
                      <label className="cursor-pointer">
                        <Paperclip /> Fayl tanlash
                        <input type="file" multiple className="sr-only" onChange={(e) => (pickFiles(kind, e.target.files), (e.target.value = ''))} />
                      </label>
                    </Button>
                  </div>
                  {files[kind].length > 0 && (
                    <ul className="space-y-1">
                      {files[kind].map((file, i) => (
                        <li key={`${file.name}-${i}`} className="flex items-center justify-between gap-2 rounded-lg bg-secondary px-3 py-1.5 text-[13px]">
                          <span className="truncate">{file.name}</span>
                          <button
                            type="button"
                            aria-label="Olib tashlash"
                            className="text-muted-foreground hover:text-foreground"
                            onClick={() => setFiles((cur) => ({ ...cur, [kind]: cur[kind].filter((_, j) => j !== i) }))}
                          >
                            <X className="size-4" />
                          </button>
                        </li>
                      ))}
                    </ul>
                  )}
                  {errors[kind] && <div className="text-[12px] text-destructive">{errors[kind]}</div>}
                </section>
              ))}
            </div>
          )}
        </div>

        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)} disabled={busy}>
            Bekor qilish
          </Button>
          <Button onClick={save} disabled={busy}>
            {busy ? <Loader2 className="animate-spin" /> : <Save />} Saqlash
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
