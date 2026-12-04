// AKM MONITORING — domen modeli.
// Bu tiplar UI'dan mustaqil: lib/validation, lib/scoring, services/ va keyinchalik
// NestJS backend DTO'lari shu yerdan meros oladi.

/* ───────────────────────── Tashkilotlar ───────────────────────── */

export type OrgLevel = 'national' | 'region' | 'district';
export type OrgType = 'Milliy kutubxona' | 'Viloyat AKM' | 'Tuman AKM' | 'Shahar AKM';

export interface WorkingHours {
  day: 'Du' | 'Se' | 'Ch' | 'Pa' | 'Ju' | 'Sh' | 'Ya';
  open: string | null; // "09:00" yoki null — dam olish kuni
  close: string | null;
}

export interface OrgPhoto {
  id: string;
  url: string;
  caption: string;
  kind: 'exterior' | 'interior' | 'hall';
  isMain?: boolean;
}

export interface MobilePoint {
  id: string;
  name: string;
  address: string;
  kind: 'ko\'chma punkt' | 'filial';
}

export interface OrgProfile {
  fullName: string;
  stir?: string;
  foundedYear?: number;
  director: {
    fullName: string;
    position: string;
    photoUrl?: string;
    phone?: string;
    email?: string;
    appointedAt?: string;
  };
  directorHistory: { fullName: string; from: string; to: string | null }[];
  address: { region: string; district: string; street: string; landmark?: string };
  location?: { lat: number; lng: number };
  contacts: { phones: string[]; email?: string; website?: string };
  workingHours: WorkingHours[];
  photos: OrgPhoto[];
  building: { areaM2?: number; readingRooms?: number; seats?: number; computers?: number; wifi?: boolean };
  social: {
    website?: string;
    facebook?: string;
    instagram?: string;
    telegramChannel?: string;
    telegramGroup?: string;
    youtube?: string;
    x?: string;
    whatsapp?: string;
  };
  mobilePoints: MobilePoint[];
  population?: number; // xizmat ko'rsatiladigan hudud aholisi (KPI: aholi qamrovi)
}

export interface ChangeLogEntry {
  id: string;
  at: string;
  by: string;
  field: string;
  from: unknown;
  to: unknown;
  note?: string;
}

export interface Organization {
  id: string;
  level: OrgLevel;
  parentId: string | null;
  name: string;
  shortName: string;
  type: OrgType;
  regionId: string;
  status: 'active' | 'archived';
  profile: OrgProfile;
  history: ChangeLogEntry[];
}

export interface Region {
  id: string;
  name: string;
  shortName: string;
  population: number;
  /** tile-map uchun katak koordinatasi (ustun, qator) */
  tile: { x: number; y: number };
}

/** Profilning "muhim" maydonlari o'zgarganda boshqaruvchi moderatsiyasiga ketadigan so'rov */
export interface ModerationRequest {
  id: string;
  orgId: string;
  field: 'name' | 'shortName' | 'type' | 'parentId' | 'profile.stir' | 'profile.fullName';
  from: unknown;
  to: unknown;
  requestedBy: string;
  requestedAt: string;
  status: 'pending' | 'approved' | 'rejected';
  decidedAt?: string;
  decidedBy?: string;
  note?: string;
}

/* ───────────────────────── Davrlar ───────────────────────── */

export type Periodicity = 'quarter' | 'half_year' | 'year';
export type PeriodKey = `${number}-Q${1 | 2 | 3 | 4}` | `${number}-H${1 | 2}` | `${number}-Y`;

/* ───────────────────────── Shablonlar ───────────────────────── */

/** form — «Модуллар.docx» (2026-11-30): ketma-ket savollar ko'rinishida to'ldiriladi (ReportForm); tuzilma va dvigatel matrix bilan bir xil */
export type TemplateKind = 'matrix' | 'single_row' | 'dynamic_list' | 'plan_fact' | 'form';
export type ValueType = 'int' | 'decimal' | 'pair' | 'text' | 'longtext' | 'url' | 'date' | 'enum' | 'file';
/** stock = "holatiga" (fond, xodimlar, obunachilar); flow = davr ichida (tashrif, yangi a'zo) */
export type Measure = 'stock' | 'flow';

export interface ColumnNode {
  key: string;
  label: string;
  children?: ColumnNode[];
  valueType?: ValueType;
  unit?: string;
  decimals?: number;
  measure?: Measure;
  /** "kitob.nomda + jurnal.nomda + …" — faqat o'qish uchun. Identifikatorlar avval
   *  ota ustun ichida (nisbiy), keyin mutlaq yo'l sifatida qidiriladi. */
  computed?: string;
  /** oldingi davr hisobotlaridan avtomatik to'ldiriladi */
  historical?: boolean;
  required?: boolean;
  note?: string;
  options?: string[];
  aggregateMode?: 'validate' | 'auto';
}

export type ChildrenRelation = 'sum' | 'subset' | 'none';

export interface RowNode {
  code: string;
  label: string;
  children?: RowNode[];
  /** sum: ota = Σ bolalar; subset ("shundan"): har bir bola ≤ ota; none: faqat guruhlash */
  childrenRelation?: ChildrenRelation;
  /** validate: AKM otani ham kiritadi, tizim tekshiradi; auto: tizim hisoblaydi */
  aggregateMode?: 'validate' | 'auto';
  /** masalan J1: "2 Fan sohalari" = "1 Umumiy fond" */
  mustEqualRow?: string;
  measure?: Measure;
  unit?: string;
  valueType?: ValueType;
  allowDynamicRows?: boolean;
  note?: string;
  /** qator formulasi, masalan J6 "T": "1 + 2 + 3" (qator kodlari yig'indisi) */
  computed?: string;
  /** juftlik qiymat yorliqlari, masalan ["nomda", "adabiyotlar soni"] */
  pairLabels?: [string, string];
  /** dinamik qator (AKM qo'shgan) — shablonda emas, submission'da saqlanadi */
  dynamic?: boolean;
}

export type Severity = 'block' | 'error' | 'warning' | 'info';
export type CompareOp = '==' | '!=' | '<' | '<=' | '>' | '>=';

export type RuleType =
  // daraxtdan avtomatik
  | 'tree_sum'
  | 'tree_subset'
  // seed / konstruktor
  | 'row_equals'
  | 'row_sum'
  | 'row_compare'
  | 'col_equals'
  | 'col_sum'
  | 'col_compare'
  | 'cross_table'
  | 'period_cumulative'
  | 'period_change'
  | 'period_unchanged'
  | 'conditional_required'
  | 'pair_compare'
  | 'value_type'
  | 'format'
  // global
  | 'required'
  | 'non_negative'
  | 'computed_mismatch'
  /** shakl umuman bo'sh (bloklovchi) */
  | 'not_empty'
  /** shakl juda kam to'ldirilgan (ogohlantirish) */
  | 'min_fill';

export interface Rule {
  id: string;
  type: RuleType;
  severity: Severity;
  /** qoida darajasidagi ayirma; berilmasa jiddiylik bo'yicha standart ayirma olinadi */
  penalty?: number;
  message: string;
  description?: string;
  enabled?: boolean;
  /** daraxtdan yoki global sozlamadan avtomatik yaratilgan — o'chirib bo'lmaydi */
  auto?: boolean;

  // operandlar (turga qarab)
  left?: string;
  right?: string;
  op?: CompareOp | 'a<=b' | 'a>=b';
  target?: string;
  of?: string[];
  /** qator qoidalari uchun ustunlar: "*" yoki ro'yxat */
  columns?: string | string[];
  /** ustun qoidalari uchun qatorlar: "*" yoki ro'yxat */
  rows?: string | string[];
  /** period_* qoidalari uchun katak manzili (wildcard bo'lishi mumkin) */
  cell?: string;
  maxChange?: number;
  if?: string;
  then?: string;
  integer?: boolean;
  format?: 'url' | 'no_composite' | 'email';
}

export interface TemplateScoring {
  maxScore: number;
  weight: number;
  /** jiddiylik bo'yicha standart ayirmalarni shu shablon uchun qayta belgilash */
  severityPenalty?: Partial<Record<Severity, number>>;
}

export interface ReportTemplate {
  id: string;
  code: string; // J1, J2 … IR
  title: string;
  description?: string;
  kind: TemplateKind;
  periodicity: Periodicity;
  version: number;
  status: 'draft' | 'published' | 'archived';
  unit?: string;
  columns: ColumnNode[];
  rows: RowNode[];
  rules: Rule[];
  /** "rowCode/col.path" — dizayn bo'yicha yopiq kataklar */
  disabledCells?: string[];
  scoring: TemplateScoring;
  appliesTo: OrgLevel[];
  /** avtomatik qoidalar uchun boshqaruvchi o'zgartirgan ball/jiddiylik */
  autoRuleOverrides?: Record<string, { penalty?: number; severity?: Severity; enabled?: boolean }>;
  /** plan_fact: qat'iy bo'limlar (I–VIII) */
  sections?: string[];
  note?: string;
  createdAt: string;
  updatedAt: string;
  publishedAt?: string;
  /** bir shablonning barcha versiyalarini bog'laydi */
  familyId: string;
}

/* ───────────────────────── Qiymatlar ───────────────────────── */

export type PairValue = { a: number | null; b: number | null };
/**
 * Qiymat semantikasi — bo'sh, nol va "tatbiq etilmaydi" farqlanadi:
 *   null = kiritilmagan (to'liqlik qoidasi ushlaydi), 0 = nol, 'NA' = tatbiq etilmaydi (sababi izohda)
 */
export type CellValue = number | PairValue | string | 'NA' | null;
export type ValueGrid = Record<string /* rowCode */, Record<string /* col.path */, CellValue>>;

/* ───────────────────────── E'lonlar ───────────────────────── */

export interface LatePolicy {
  perDay: number;
  cap: number;
  graceDays: number;
}

export interface Campaign {
  id: string;
  title: string;
  period: PeriodKey;
  templateIds: { templateId: string; version: number }[];
  audience: { levels: OrgLevel[]; regionIds?: string[]; orgIds?: string[] };
  opensAt: string;
  deadline: string;
  reminders: number[]; // muddatdan necha kun oldin
  latePolicy: LatePolicy;
  status: 'draft' | 'published' | 'closed';
  /** alohida tashkilotlar uchun uzaytirilgan muddat */
  extensions: { orgId: string | null; deadline: string; reason: string; at: string; by: string }[];
  createdAt: string;
  createdBy: string;
  publishedAt?: string;
  closedAt?: string;
  /** e'lon qilingan paytdagi ball sozlamalari nusxasi (keyingi o'zgarishlar ta'sir qilmaydi) */
  scoringSnapshot?: ScoringSettings;
}

/* ───────────────────────── Hisobotlar ───────────────────────── */

export type SubmissionStatus = 'not_started' | 'draft' | 'submitted' | 'in_review' | 'returned' | 'accepted' | 'missed';

export interface CellComment {
  id: string;
  cell: string; // "rowCode/col.path"
  author: string;
  authorRole: Role;
  text: string;
  at: string;
  kind: 'akm' | 'manager' | 'import' | 'na_reason';
  resolved?: boolean;
}

export interface Attachment {
  id: string;
  name: string;
  size: number;
  mime: string;
  uploadedAt: string;
  uploadedBy: string;
  /** qaysi qatorga (IR dalil) yoki butun hisobotga tegishli */
  rowCode?: string;
  dataUrl?: string;
}

export interface AutoFix {
  label: string;
  patches: { row: string; col: string; value: CellValue }[];
}

export interface Finding {
  /** barqaror kalit: ruleId@where — asoslash va izohlar shunga bog'lanadi */
  key: string;
  ruleId: string;
  ruleType: RuleType;
  templateCode: string;
  severity: Severity;
  penalty: number;
  /** to'liq manzillar: "J2:2/yosh.y6_15" */
  cells: string[];
  /** qisqa joy: "2/yosh.y6_15" yoki qator qoidalari uchun "1" */
  where: string;
  expected: CellValue | null;
  actual: CellValue | null;
  diff: number | null;
  message: string;
  autoFix?: AutoFix;
  auto?: boolean;
  /** topilma qaysi qiymatlar uchun chiqqani (qisqa xesh) — asoslash eskirganini aniqlash uchun */
  stamp?: string;
}

export interface Justification {
  id: string;
  findingKey: string;
  ruleId: string;
  text: string;
  author: string;
  createdAt: string;
  status: 'pending' | 'accepted' | 'rejected';
  decidedAt?: string;
  decidedBy?: string;
  decisionNote?: string;
  /** izoh yozilgan paytdagi topilma qiymatlari (Finding.stamp); qiymat o'zgarsa izoh eskiradi */
  valueStamp?: string;
}

export interface RuleDeduction {
  ruleId: string;
  severity: Severity;
  findings: number;
  raw: number;
  restored: number;
  capped: number;
  message: string;
}

export interface ScoreBreakdown {
  base: number;
  deductions: RuleDeduction[];
  emptyRequired: { count: number; penalty: number };
  blockers: number;
  total: number;
}

export interface StatusEvent {
  id: string;
  from: SubmissionStatus | null;
  to: SubmissionStatus;
  at: string;
  by: string;
  byRole: Role;
  note?: string;
  /** qaytarishda izoh qoldirilgan kataklar */
  cells?: string[];
  /** shu paytdagi ball (yuborishda qotiriladi) */
  score?: number;
}

export interface SubmissionVersion {
  version: number;
  at: string;
  values: ValueGrid;
  score: number;
}

export interface Submission {
  id: string;
  campaignId: string;
  orgId: string;
  templateId: string;
  templateVersion: number;
  status: SubmissionStatus;
  values: Record<string /*rowCode*/, Record<string /*col.path*/, CellValue>>;
  /** AKM qo'shgan dinamik qatorlar: ota qator kodi → qatorlar */
  dynamicRows?: Record<string, RowNode[]>;
  comments: CellComment[];
  attachments: Attachment[];
  findings: Finding[];
  justifications: Justification[];
  score: ScoreBreakdown;
  /** yuborilgan paytda qotirilgan yakuniy ball (qaytarilganlik jarimasi bilan) */
  frozenScore?: number;
  submittedAt?: string;
  acceptedAt?: string;
  returnCount: number;
  lateDays?: number;
  history: StatusEvent[];
  versions: SubmissionVersion[];
  updatedAt: string;
  /** Excel yoki eski tizimdan import qilinganda eslatmalar */
  importNotes?: string[];
}

/* ───────────────────────── Ball sozlamalari ───────────────────────── */

export interface ScoringSettings {
  base: number;
  severity: Record<Severity, { penalty: number; label: string; blocksSubmit?: boolean; justifiable?: boolean }>;
  perRuleCap: number;
  emptyRequiredCell: { penalty: number; cap: number };
  late: LatePolicy;
  returnedForRevision: { penalty: number };
  justification: { restoresPenaltyWhenAccepted: boolean; acceptedBy: string };
  templateWeights: Record<string, number>;
  qualityIndex: { completeness: number; consistency: number; timeliness: number };
  updatedAt?: string;
}

/* ───────────────────────── Foydalanuvchilar ───────────────────────── */

export type Role = 'leader' | 'manager' | 'akm';

export interface User {
  id: string;
  fullName: string;
  login: string;
  roles: Role[];
  orgId: string;
  phone?: string;
  email?: string;
  position?: string;
}

export interface AppNotification {
  id: string;
  userRole: Role;
  orgId?: string; // AKM uchun — qaysi tashkilotga
  kind:
    | 'campaign_published'
    | 'deadline_soon'
    | 'deadline_missed'
    | 'report_returned'
    | 'report_accepted'
    | 'justification_decided'
    | 'profile_approved'
    | 'report_received'
    | 'justification_received'
    | 'moderation_request'
    | 'reminder';
  title: string;
  body: string;
  at: string;
  read: boolean;
  href?: string;
}
