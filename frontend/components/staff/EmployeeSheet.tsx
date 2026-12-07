'use client';

// Xodim kartasi (yon panel): ma'lumotlar, hujjatlar (buyruqlar), tahrirlash, ishdan bo'shatish / bekor qilish.

import { useEffect, useState, type ReactNode } from 'react';
import { Download, FileText, Loader2, Paperclip, Pencil, RotateCcw, Trash2, TriangleAlert, UserMinus } from 'lucide-react';
import { toast } from 'sonner';
import { cn } from '@/lib/utils';
import { fmtDate, fmtDateTime } from '@/lib/format';
import { checkAnyFile } from '@/lib/fileCheck';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Textarea } from '@/components/ui/textarea';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from '@/components/ui/sheet';
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { TONE } from '@/components/common/badges';
import { ErrorState } from '@/components/common/states';
import {
  DISMISSAL_LABEL,
  DOC_KIND_LABEL,
  documentHref,
  EDUCATION_LABEL,
  fieldErrors,
  GENDER_LABEL,
  getEmployee,
  removeDocument,
  updateEmployee,
  uploadDocument,
  type DismissalReason,
  type DocumentKind,
  type EmployeeDetail,
} from '@/services/staff';

const today = () => new Date().toLocaleDateString('sv-SE');
const fmtSize = (n: number) => (n >= 1024 * 1024 ? `${(n / 1024 / 1024).toFixed(1)} MB` : `${Math.max(1, Math.round(n / 1024))} KB`);
const yesNo = (v: boolean) => (v ? 'ha' : "yo'q");

export function StatusPill({ status }: { status: 'active' | 'dismissed' }) {
  return status === 'active' ? (
    <span className={cn('inline-flex h-[22px] items-center gap-1.5 rounded-full px-2 text-[12px] font-medium whitespace-nowrap', TONE.green)}>
      <span className="size-1.5 rounded-full bg-[#2bb596]" /> Ishlayapti
    </span>
  ) : (
    <span className={cn('inline-flex h-[22px] items-center gap-1.5 rounded-full px-2 text-[12px] font-medium whitespace-nowrap', TONE.slate)}>
      <span className="size-1.5 rounded-full bg-[#a4acb9]" /> Bo&apos;shatilgan
    </span>
  );
}

function Info({ k, v }: { k: string; v: ReactNode }) {
  return (
    <div className="min-w-0">
      <dt className="text-[12px] text-muted-foreground">{k}</dt>
      <dd className="text-[14px] break-words">{v || '—'}</dd>
    </div>
  );
}

export function EmployeeSheet({
  employeeId,
  onOpenChange,
  onEdit,
  onChanged,
}: {
  employeeId: number | null;
  onOpenChange: (open: boolean) => void;
  onEdit: (employee: EmployeeDetail) => void;
  onChanged: (employee: EmployeeDetail) => void;
}) {
  const [data, setData] = useState<EmployeeDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loadedId, setLoadedId] = useState<number | null>(null);
  const [kind, setKind] = useState<DocumentKind>('objective');
  const [number, setNumber] = useState('');
  const [issuedAt, setIssuedAt] = useState('');
  const [uploading, setUploading] = useState(false);
  const [dismissOpen, setDismissOpen] = useState(false);
  const [reload, setReload] = useState(0);

  // yopilayotganda (id → null) oxirgi ma'lumot ko'rinib turadi — faqat boshqa xodim ochilganda tozalanadi
  if (employeeId !== loadedId && employeeId !== null) {
    setLoadedId(employeeId);
    setData(null);
    setError(null);
  }

  useEffect(() => {
    if (employeeId === null) return;
    let alive = true;
    getEmployee(employeeId)
      .then((d) => alive && setData(d))
      .catch((e) => alive && setError((e as Error).message));
    return () => {
      alive = false;
    };
  }, [employeeId, reload]);

  const refresh = async () => {
    if (employeeId === null) return;
    const d = await getEmployee(employeeId);
    setData(d);
    onChanged(d);
  };

  const upload = async (list: FileList | null) => {
    if (!data) return;
    const files = Array.from(list ?? []);
    setUploading(true);
    try {
      for (const file of files) {
        const problem = await checkAnyFile(file);
        if (problem) {
          toast.error(problem);
          continue;
        }
        try {
          await uploadDocument(data.id, file, { kind, number: number.trim(), issuedAt: issuedAt || null });
          toast.success(`«${file.name}» yuklandi`);
        } catch (e) {
          const fe = fieldErrors(e);
          toast.error(fe.file ? `«${file.name}»: ${fe.file}` : (e as Error).message);
        }
      }
      setNumber('');
      setIssuedAt('');
      await refresh();
    } finally {
      setUploading(false);
    }
  };

  const remove = async (docId: number, name: string) => {
    if (!data || !window.confirm(`«${name}» hujjatini olib tashlaysizmi?`)) return;
    try {
      await removeDocument(data.id, docId);
      toast.success('Hujjat olib tashlandi');
      await refresh();
    } catch (e) {
      toast.error((e as Error).message);
    }
  };

  const restore = async () => {
    if (!data || !window.confirm("Bo'shatish bekor qilinsinmi? (xato kiritilgan bo'lsa)")) return;
    try {
      const d = await updateEmployee(data.id, data.version, { dismissedAt: null });
      setData(d);
      onChanged(d);
      toast.success("Bo'shatish bekor qilindi");
    } catch (e) {
      toast.error((e as Error).message);
    }
  };

  return (
    <Sheet open={employeeId !== null} onOpenChange={onOpenChange}>
      <SheetContent className="w-full overflow-y-auto sm:max-w-xl">
        <SheetHeader className="border-b">
          <SheetTitle className="pr-8">{data?.fullName ?? 'Xodim'}</SheetTitle>
          <SheetDescription>{data ? `${data.positionName ?? ''} · ${data.orgName ?? ''}` : 'Yuklanmoqda…'}</SheetDescription>
        </SheetHeader>

        {error ? (
          <ErrorState description={error} onRetry={() => (setError(null), setReload((n) => n + 1))} />
        ) : !data ? (
          <div className="flex justify-center p-10 text-muted-foreground">
            <Loader2 className="animate-spin" />
          </div>
        ) : (
          <div className="space-y-6 p-4">
            <div className="flex flex-wrap items-center gap-2">
              <StatusPill status={data.status} />
              {data.isManagement && <span className={cn('inline-flex h-[22px] items-center rounded-full px-2 text-[12px] font-medium', TONE.violet)}>Boshqaruv xodimi</span>}
              <div className="ml-auto flex flex-wrap gap-2">
                {data.canEdit && (
                  <>
                    <Button size="sm" variant="outline" onClick={() => onEdit(data)}>
                      <Pencil /> Tahrirlash
                    </Button>
                    {data.status === 'active' ? (
                      <Button size="sm" variant="outline" onClick={() => setDismissOpen(true)}>
                        <UserMinus /> Ishdan bo&apos;shatildi
                      </Button>
                    ) : (
                      <Button size="sm" variant="outline" onClick={restore}>
                        <RotateCcw /> Bekor qilish
                      </Button>
                    )}
                  </>
                )}
              </div>
            </div>

            {data.status === 'dismissed' && (
              <div className="rounded-xl border bg-secondary px-4 py-3 text-[13px]">
                <b>{fmtDate(data.dismissedAt)}</b> da ishdan bo&apos;shatilgan — {data.dismissalReason ? DISMISSAL_LABEL[data.dismissalReason] : ''}
                {data.dismissalNote ? `. ${data.dismissalNote}` : ''}
              </div>
            )}

            <dl className="grid grid-cols-2 gap-x-4 gap-y-3">
              <Info k="Bo'limi" v={data.departmentName ?? "ko'rsatilmagan"} />
              <Info k="Lavozimi" v={data.positionName} />
              <Info k="Tug'ilgan sana" v={`${fmtDate(data.birthDate)} (${data.age ?? '—'} yosh)`} />
              <Info k="Jinsi" v={GENDER_LABEL[data.gender]} />
              <Info k="Ma'lumoti" v={EDUCATION_LABEL[data.education]} />
              <Info k="Stavka" v={data.rate} />
              <Info k="Ishga qabul qilingan" v={fmtDate(data.hiredAt)} />
              <Info k="Umumiy staj" v={data.experienceYears === null ? '—' : `${data.experienceYears} yil (oldingi: ${data.priorExperienceYears})`} />
              <Info k="Telefon" v={data.phone} />
              <Info k="Malaka oshirish kursi" v={data.training.lastCourseAt ? `${fmtDate(data.training.lastCourseAt)}${data.training.courseRecent ? '' : ' — 3 yildan oshgan'}` : "o'tmagan"} />
              <Info k="Seminar / vebinar / sertifikat" v={`${yesNo(data.training.seminars)} / ${yesNo(data.training.webinars)} / ${yesNo(data.training.certificates)}`} />
              <Info
                k="Raqamli ko'nikmalar"
                v={
                  [data.skills.librarySystems && 'kutubxona tizimlari', data.skills.excel && 'Excel', data.skills.eResources && 'elektron resurslar', data.skills.socialMedia && 'ijtimoiy media']
                    .filter(Boolean)
                    .join(', ') || "yo'q"
                }
              />
              {data.note && (
                <div className="col-span-2">
                  <Info k="Izoh" v={data.note} />
                </div>
              )}
              <div className="col-span-2 text-[12px] text-muted-foreground">Oxirgi o&apos;zgarish: {fmtDateTime(data.updatedAt)}</div>
            </dl>

            <section className="space-y-3">
              <div className="text-[15px] font-semibold">Hujjatlar ({data.documents.length})</div>
              {!data.hasObjective && (
                <div className={cn('flex items-center gap-2 rounded-xl px-3 py-2 text-[13px]', TONE.amber)}>
                  <TriangleAlert className="size-4 shrink-0" /> Obyektivka biriktirilmagan
                  {data.canEdit && <span className="text-[12px] opacity-80">— quyida «Obyektivka» turini tanlab yuklang</span>}
                </div>
              )}
              {data.documents.length === 0 ? (
                <div className="rounded-xl border border-dashed px-4 py-5 text-center text-[13px] text-muted-foreground">Buyruq yoki boshqa hujjat biriktirilmagan</div>
              ) : (
                <ul className="divide-y rounded-xl border">
                  {data.documents.map((d) => (
                    <li key={d.id} className="flex items-center gap-3 px-3 py-2.5">
                      <FileText className="size-5 shrink-0 text-muted-foreground" />
                      <div className="min-w-0 flex-1">
                        <div className="truncate text-[14px] font-medium">{d.name}</div>
                        <div className="text-[12px] text-muted-foreground">
                          {DOC_KIND_LABEL[d.kind]}
                          {d.number ? ` · № ${d.number}` : ''}
                          {d.issuedAt ? ` · ${fmtDate(d.issuedAt)}` : ''} · {fmtSize(d.size)}
                        </div>
                      </div>
                      <Button size="icon" variant="ghost" asChild aria-label="Yuklab olish">
                        <a href={documentHref(data.id, d.id)} download={d.name}>
                          <Download />
                        </a>
                      </Button>
                      {data.canEdit && (
                        <Button size="icon" variant="ghost" aria-label="Olib tashlash" onClick={() => remove(d.id, d.name)}>
                          <Trash2 />
                        </Button>
                      )}
                    </li>
                  ))}
                </ul>
              )}
              {data.canEdit && (
                <div className="space-y-3 rounded-xl border p-3">
                  <div className="grid grid-cols-2 gap-3">
                    <div className="col-span-2 space-y-1.5">
                      <Label>Turi</Label>
                      <Select value={kind} onValueChange={(v) => setKind(v as DocumentKind)}>
                        <SelectTrigger className="w-full">
                          <SelectValue />
                        </SelectTrigger>
                        <SelectContent>
                          {(Object.keys(DOC_KIND_LABEL) as DocumentKind[]).map((k) => (
                            <SelectItem key={k} value={k}>
                              {DOC_KIND_LABEL[k]}
                            </SelectItem>
                          ))}
                        </SelectContent>
                      </Select>
                    </div>
                    <div className="space-y-1.5">
                      <Label>Buyruq raqami</Label>
                      <Input value={number} onChange={(e) => setNumber(e.target.value)} placeholder="ixtiyoriy" />
                    </div>
                    <div className="space-y-1.5">
                      <Label>Sanasi</Label>
                      <Input type="date" value={issuedAt} onChange={(e) => setIssuedAt(e.target.value)} />
                    </div>
                  </div>
                  <Button variant="outline" size="sm" asChild disabled={uploading}>
                    <label className={cn('cursor-pointer', uploading && 'pointer-events-none opacity-60')}>
                      {uploading ? <Loader2 className="animate-spin" /> : <Paperclip />} Fayl(lar) yuklash
                      <input type="file" multiple className="sr-only" onChange={(e) => (upload(e.target.files), (e.target.value = ''))} />
                    </label>
                  </Button>
                  <div className="text-[12px] text-muted-foreground">Istalgan tur (Word, Excel, PDF, rasm …), 20 MB gacha. Dastur va skript fayllari qabul qilinmaydi.</div>
                </div>
              )}
            </section>
          </div>
        )}
        {data && (
          <DismissDialog
            key={`${data.id}-${data.version}`}
            open={dismissOpen}
            onOpenChange={setDismissOpen}
            employee={data}
            onDone={async (d) => {
              setData(d);
              onChanged(d);
            }}
          />
        )}
      </SheetContent>
    </Sheet>
  );
}

function DismissDialog({
  open,
  onOpenChange,
  employee,
  onDone,
}: {
  open: boolean;
  onOpenChange: (o: boolean) => void;
  employee: EmployeeDetail;
  onDone: (d: EmployeeDetail) => void;
}) {
  const [date, setDate] = useState(today());
  const [reason, setReason] = useState<DismissalReason | ''>('');
  const [note, setNote] = useState('');
  const [file, setFile] = useState<File | null>(null);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);

  const save = async () => {
    if (!reason) return setErrors({ dismissalReason: 'Sababni tanlang' });
    if (file) {
      const problem = await checkAnyFile(file);
      if (problem) return setErrors({ file: problem });
    }
    setBusy(true);
    try {
      let d = await updateEmployee(employee.id, employee.version, { dismissedAt: date, dismissalReason: reason, dismissalNote: note.trim() });
      if (file) {
        try {
          await uploadDocument(employee.id, file, { kind: 'dismissal_order', issuedAt: date });
          d = await getEmployee(employee.id);
        } catch (e) {
          toast.error(`Buyruq yuklanmadi: ${(e as Error).message}`);
        }
      }
      toast.success(`${employee.fullName} — ishdan bo'shatilgan deb belgilandi`);
      onDone(d);
      onOpenChange(false);
    } catch (e) {
      const fe = fieldErrors(e);
      setErrors(fe);
      if (!Object.keys(fe).length) toast.error((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Dialog open={open} onOpenChange={(o) => !busy && onOpenChange(o)}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>Ishdan bo&apos;shatildi</DialogTitle>
          <DialogDescription>Xodim yozuvi o&apos;chirilmaydi — «bo&apos;shatilgan» deb belgilanadi va statistikada kadrlar oqimiga tushadi. Xato bo&apos;lsa, keyin bekor qilish mumkin.</DialogDescription>
        </DialogHeader>
        <div className="space-y-4">
          <div className="space-y-1.5">
            <Label>Bo&apos;shatilgan sana</Label>
            <Input type="date" value={date} max={today()} onChange={(e) => setDate(e.target.value)} />
            {errors.dismissedAt && <div className="text-[12px] text-destructive">{errors.dismissedAt}</div>}
          </div>
          <div className="space-y-1.5">
            <Label>Sababi</Label>
            <Select value={reason} onValueChange={(v) => setReason(v as DismissalReason)}>
              <SelectTrigger className="w-full">
                <SelectValue placeholder="Tanlang" />
              </SelectTrigger>
              <SelectContent>
                {(Object.keys(DISMISSAL_LABEL) as DismissalReason[]).map((r) => (
                  <SelectItem key={r} value={r}>
                    {DISMISSAL_LABEL[r]}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
            {errors.dismissalReason && <div className="text-[12px] text-destructive">{errors.dismissalReason}</div>}
          </div>
          <div className="space-y-1.5">
            <Label>Izoh</Label>
            <Textarea rows={2} value={note} onChange={(e) => setNote(e.target.value)} placeholder="Ixtiyoriy" />
          </div>
          <div className="space-y-1.5">
            <Label>Bo&apos;shatish buyrug&apos;i (ixtiyoriy)</Label>
            <Input type="file" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
            {errors.file && <div className="text-[12px] text-destructive">{errors.file}</div>}
          </div>
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)} disabled={busy}>
            Bekor qilish
          </Button>
          <Button onClick={save} disabled={busy}>
            {busy ? <Loader2 className="animate-spin" /> : <UserMinus />} Saqlash
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
