/** Response shapes used by the UI (requests are generated in types.gen.ts). */
export type Num = number | "inf" | "-inf" | null;
export type Packed = number[] | { dtype: "float64" | "int64"; b64: string };

export interface Warning {
  key: string;
  severity: string;
  text: string;
  attaches_to: string;
  details?: Record<string, unknown>;
}

export interface Finding {
  rule: string;
  severity: "error" | "warning" | "info";
  message: string;
  rows: number;
  columns: string[];
  details: Record<string, unknown>;
}

export interface Mapping {
  roles: Record<string, string>;
  label: string | null;
  positive: string | null;
  negative: string | null;
  needs_confirmation: boolean;
  notes: [string, string, string][];
  label_values: string[];
}

export interface DatasetResponse {
  session_id: string;
  revision: number;
  dataset: { name: string; original_name: string; rows: number | null; columns: string[] };
  needs_sheet: boolean;
  sheets?: string[];
  preview?: { columns: string[]; rows: (string | number)[][] };
  mapping?: Mapping | null;
  findings?: Finding[];
  analysis_allowed?: boolean;
  notice?: string | null;
  label_counts?: Record<string, number>;
  handling?: Record<string, unknown>;
  handling_summary?: {
    feature: string;
    missing: { policy: string; cells: number };
    infinite: { policy: string; cells: number };
    sentinel: { value: number; cells: number; treated_as_missing: boolean } | null;
  }[];
}

export interface SessionSummary {
  session_id: string;
  dataset_name: string;
  rows: number | null;
  split_version: number | null;
  seed: number;
  mode: "guided" | "expert";
  revision: number;
  can_undo: boolean;
  can_redo: boolean;
  has_mapping: boolean;
  n_models: number;
  acknowledged: AcknowledgedWarning[];
  /** A walkthrough's practice session (spec §13.1). */
  sandbox?: boolean;
  /** Present on GET /api/session only. */
  config?: Record<string, unknown>;
}

export interface AcknowledgedWarning {
  key: string;
  about: string;
  step: "load" | "profile" | "single" | "split" | "combine" | "report";
}

export interface MetricCard {
  key: string;
  value: number | null;
  ci: [number | null, number | null] | null;
}

export interface Counts {
  tp: number;
  fp: number;
  fn: number;
  tn: number;
}

export interface ThresholdResult {
  feature: string;
  part: string;
  direction: "upper" | "lower";
  criterion: string;
  params: Record<string, unknown>;
  index: number;
  grid_size: number;
  threshold: Num;
  value: Num;
  rule: string;
  feasible: boolean;
  message: string | null;
  nearest_achievable: { index: number; threshold: Num; tpr: number; fpr: number } | null;
  sentence: string;
  confusion: { counts: Counts; row_pct: { tp: number | null; fn: number | null; fp: number | null; tn: number | null } };
  metrics: MetricCard[];
  parts: Record<string, MetricCard[]>;
  warnings: Warning[];
  revision: number;
  form?: "threshold" | "band";
  /** Identifies the operating point (threshold or band) that the numbers belong to. */
  point?: string;
  deployment?: { prevalence: number; precision: number | null; npv: number | null } | null;
}

export interface RocResult {
  feature: string;
  part: string;
  n: number;
  direction: "upper" | "lower";
  auto: boolean;
  badge: string | null;
  auc: number;
  auc_label: string;
  auc_ci: [number, number];
  pauc: { raw: number; standardized: number; alpha: number };
  ap: number;
  roc: { fpr: Packed; tpr: Packed };
  pr: { recall: Packed; precision: Packed };
  grid: { thresholds: Packed; tp: Packed; fp: Packed; P: number; N: number };
  pr_promoted: boolean;
}

export interface RankingRow {
  feature: string;
  missing_pct: number;
  direction: "upper" | "lower" | null;
  auc_corrected: number | null;
  auc_ci?: [number, number];
  pauc: { raw: number; standardized: number; alpha: number } | null;
  ks: number | null;
  tpr_at_target_fpr: number | null;
  target_fpr_used: number;
  youden_j: number | null;
  youden_threshold: Num;
  sparkline: { edges: number[]; pos: number[]; neg: number[] } | null;
  unavailable: string | null;
  excluded: boolean;
  warnings?: string[];
}

export interface Ranking {
  rows: RankingRow[];
  part: string;
  pairwise?: { features: string[]; p: (number | null)[][] } & Record<string, unknown>;
}
