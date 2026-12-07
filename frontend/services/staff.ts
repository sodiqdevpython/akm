/**
 * Xodimlar (kadrlar) moduli — `/api/staff/…` (backend/docs/staff-spec.md).
 *
 * AKM rahbari xodimlarini o'zi kiritadi, ma'lumot darhol amalda (moderatsiya yo'q). Boshqaruvchi va rahbar hammasini
 * so'rovsiz ko'radi. Xodim o'chirilmaydi — «bo'shatilgan» deb belgilanadi. Faqat server (DRF) rejimida ishlaydi.
 */

import { drfForm, drfHref, drfJson, DRF_ENABLED } from './drf';

export const STAFF_AVAILABLE = DRF_ENABLED;

export type Gender = 'male' | 'female';
export type Education = 'higher_specialist' | 'higher_other' | 'secondary_specialist' | 'secondary_other';
export type DismissalReason = 'own_will' | 'released' | 'other';
export type DocumentKind = 'hire_order' | 'objective' | 'dismissal_order' | 'other';
export type EmployeeStatus = 'active' | 'dismissed';

export const GENDER_LABEL: Record<Gender, string> = { male: 'Erkak', female: 'Ayol' };
export const EDUCATION_LABEL: Record<Education, string> = {
  higher_specialist: "Oliy ma'lumotli (mutaxassis)",
  higher_other: "Oliy ma'lumotli (nomutaxassis)",
  secondary_specialist: "O'rta maxsus (mutaxassis)",
  secondary_other: "O'rta maxsus (nomutaxassis)",
};
export const DISMISSAL_LABEL: Record<DismissalReason, string> = {
  own_will: "O'z xohishiga ko'ra",
  released: 'Lavozimdan ozod etilgan',
  other: 'Boshqa sabab',
};
export const DOC_KIND_LABEL: Record<DocumentKind, string> = {
  hire_order: "Ishga qabul qilish buyrug'i",
  objective: 'Obyektivka',
  dismissal_order: "Ishdan bo'shatish buyrug'i",
  other: 'Boshqa hujjat',
};

export interface Training {
  lastCourseAt: string | null;
  seminars: boolean;
  webinars: boolean;
  certificates: boolean;
  courseRecent?: boolean;
}
export interface Skills {
  librarySystems: boolean;
  excel: boolean;
  eResources: boolean;
  socialMedia: boolean;
}

export interface Employee {
  id: number;
  orgId: number;
  orgName: string | null;
  regionId: number | null;
  fullName: string;
  birthDate: string;
  age: number | null;
  gender: Gender;
  /** null — bo'limsiz (bo'limlar kiritilishidan oldingi yozuv) */
  departmentId: number | null;
  /** sektor uchun «Bo'lim › Sektor» */
  departmentName: string | null;
  positionId: number;
  positionName: string | null;
  isManagement: boolean;
  education: Education;
  rate: number;
  hiredAt: string;
  priorExperienceYears: number;
  experienceYears: number | null;
  phone: string;
  training: Training;
  skills: Skills;
  note: string;
  status: EmployeeStatus;
  dismissedAt: string | null;
  dismissalReason: DismissalReason | null;
  dismissalNote: string;
  documentCount: number;
  /** obyektivka biriktirilganmi */
  hasObjective: boolean;
  version: number;
  createdAt: string | null;
  updatedAt: string | null;
}

export interface EmployeeDocument {
  id: number;
  employeeId: number;
  kind: DocumentKind;
  number: string;
  issuedAt: string | null;
  name: string;
  size: number;
  mime: string;
  uploadedAt: string | null;
}

export interface EmployeeDetail extends Omit<Employee, 'documentCount'> {
  documentCount: number;
  documents: EmployeeDocument[];
  canEdit: boolean;
}

export interface Position {
  id: number;
  name: string;
  isManagement: boolean;
  isActive: boolean;
  order: number;
  version: number;
  employees?: number;
}

/** Bo'lim (yoki sektor — `parentId`) va unda tanlanadigan lavozimlar. Ro'yxat tashkilot darajasiga qarab: viloyat / tuman AKM */
export interface Department {
  id: number;
  name: string;
  path: string;
  level: 'region' | 'district';
  parentId: number | null;
  order: number;
  isActive: boolean;
  employees?: number;
  positions: { id: number; name: string; isManagement: boolean }[];
}

/** Yaratish / tahrirlash tanasi (`PATCH` da qisman) */
export interface EmployeeInput {
  orgId?: number;
  fullName?: string;
  birthDate?: string;
  gender?: Gender;
  departmentId?: number | null;
  positionId?: number | null;
  education?: Education;
  rate?: number;
  hiredAt?: string;
  priorExperienceYears?: number;
  phone?: string;
  training?: Omit<Training, 'courseRecent'>;
  skills?: Skills;
  note?: string;
  dismissedAt?: string | null;
  dismissalReason?: DismissalReason | '';
  dismissalNote?: string;
}

export interface EmployeeFilters {
  orgId?: string | number;
  regionId?: string | number;
  status?: 'active' | 'dismissed' | 'all';
}

export interface OrgStaffRow {
  orgId: number;
  name: string;
  shortName: string;
  level: string;
  regionId: number;
  regionName: string;
  approvedUnits: number | null;
  activeCount: number;
  occupiedUnits: number;
  vacancy: number | null;
  hired: number;
  dismissed: number;
  turnoverRate: number | null;
  lastUpdatedAt: string | null;
}

export interface StaffStats {
  dateFrom: string;
  dateTo: string;
  asOf: string;
  summary: Omit<OrgStaffRow, 'orgId' | 'name' | 'shortName' | 'level' | 'regionId' | 'regionName' | 'lastUpdatedAt'> & {
    orgsWithUnits: number;
    orgsTotal: number;
    orgsWithEmployees: number;
  };
  gender: Partial<Record<Gender, number>>;
  education: Partial<Record<Education, number>>;
  age: Record<string, number>;
  experience: Record<string, number>;
  averageExperience: number | null;
  training: { courseRecent: number; courseOverdue: number; seminars: number; webinars: number; certificates: number };
  skills: Record<keyof Skills, number>;
  dismissalReasons: Record<DismissalReason, number>;
  management: number;
  positions: { positionId: number; name: string; isManagement: boolean; count: number }[];
  departments: { departmentId: number | null; name: string | null; count: number }[];
  byOrg: OrgStaffRow[];
}

function query(params: Record<string, string | number | boolean | undefined | null>): string {
  const q = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) if (v !== undefined && v !== null && v !== '' && v !== 'all-orgs') q.set(k, String(v));
  const s = q.toString();
  return s ? `?${s}` : '';
}

const PAGE = 1000;

/** Filtr bo'yicha BARCHA xodimlar (sahifalab yig'iladi — jadval o'zi sahifalaydi) */
export async function listEmployees(filters: EmployeeFilters): Promise<Employee[]> {
  const out: Employee[] = [];
  for (let page = 1; ; page++) {
    const r = await drfJson<{ results: Employee[]; count: number }>('GET', `/staff/employees${query({ ...filters, page, pageSize: PAGE })}`);
    out.push(...r.results);
    if (out.length >= r.count || r.results.length === 0) return out;
  }
}

export const getEmployee = (id: number) => drfJson<EmployeeDetail>('GET', `/staff/employees/${id}`);
export const createEmployee = (body: EmployeeInput) => drfJson<EmployeeDetail>('POST', '/staff/employees', body);
export const updateEmployee = (id: number, version: number, changes: EmployeeInput) =>
  drfJson<EmployeeDetail>('PATCH', `/staff/employees/${id}`, { version, ...changes });

export function uploadDocument(id: number, file: File, meta: { kind: DocumentKind; number?: string; issuedAt?: string | null }) {
  const form = new FormData();
  form.append('file', file, file.name);
  form.append('kind', meta.kind);
  if (meta.number) form.append('number', meta.number);
  if (meta.issuedAt) form.append('issuedAt', meta.issuedAt);
  return drfForm<EmployeeDocument>(`/staff/employees/${id}/documents`, form);
}
export const removeDocument = (id: number, docId: number) => drfJson<void>('DELETE', `/staff/employees/${id}/documents/${docId}`);
export const documentHref = (id: number, docId: number) => drfHref(`/staff/employees/${id}/documents/${docId}/download`);
export const exportHref = (filters: EmployeeFilters) => drfHref(`/staff/employees/export${query({ ...filters })}`);

/** Bo'limlar: `orgId` — o'sha tashkilot darajasi; berilmasa `level`, u ham bo'lmasa — o'z tashkilotingiz darajasi */
export async function listDepartments(params: { orgId?: string | number; level?: 'region' | 'district' } = {}): Promise<Department[]> {
  return (await drfJson<{ results: Department[] }>('GET', `/staff/departments${query(params)}`)).results;
}

export async function listPositions(includeInactive = false): Promise<Position[]> {
  return (await drfJson<{ results: Position[] }>('GET', `/staff/positions${includeInactive ? '?includeInactive=true' : ''}`)).results;
}
export const createPosition = (body: { name: string; isManagement?: boolean; isActive?: boolean; order?: number }) =>
  drfJson<Position>('POST', '/staff/positions', body);
export const updatePosition = (id: number, version: number, changes: Partial<Pick<Position, 'name' | 'isManagement' | 'isActive' | 'order'>>) =>
  drfJson<Position>('PATCH', `/staff/positions/${id}`, { version, ...changes });

export const getStats = (params: { orgId?: string | number; regionId?: string | number; dateFrom?: string; dateTo?: string }) =>
  drfJson<StaffStats>('GET', `/staff/stats${query(params)}`);
export const setUnits = (orgId: number | string, approvedUnits: number) =>
  drfJson<{ orgId: number; approvedUnits: number }>('PUT', `/staff/units/${orgId}`, { approvedUnits });

/** Server xatosidagi maydon xabarlari: `{errors: {field: [..]}}` → birinchi xabarlar */
export function fieldErrors(e: unknown): Record<string, string> {
  const body = (e as { body?: { errors?: Record<string, unknown> } })?.body;
  const out: Record<string, string> = {};
  for (const [k, v] of Object.entries(body?.errors ?? {})) {
    const first = Array.isArray(v) ? v[0] : typeof v === 'object' && v ? Object.values(v as Record<string, unknown>).flat()[0] : v;
    out[k] = String(first ?? '');
  }
  return out;
}
