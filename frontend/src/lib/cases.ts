import type { RiskItem } from "./types";

export interface Project {
  id: number;
  name: string;
  uf: string | null;
  reference_date: string | null;
  demo: boolean;
  covered_days?: number;
  can_edit: boolean;
  members?: { username: string; role: string }[];
}

export interface Projects {
  username: string;
  admin: boolean;
  projects: Project[];
  sources: Record<string, { last_success: string | null; stale: boolean }>;
}

export interface Origin {
  id: number;
  source: string;
  url: string;
  original_id: string;
  fact_date: string | null;
  collected_at: string;
  run_id: number;
}

export const statuses = {
  open: "Novo", investigating: "Em análise", closed: "Encerrado", dismissed: "Descartado",
};

export interface CaseRow {
  id: number;
  project_id: number;
  asset_id: string;
  asset_name: string;
  demo: boolean;
  uf: string;
  score: number;
  level: string;
  count: number;
  distance: number;
  status: keyof typeof statuses;
  assignee: string | null;
  updated_at: string;
  version: number;
}

interface Fire {
  id: string;
  title: string;
  lat: number;
  lon: number;
  dist_km: number;
  frp: number | null;
  at: string;
  origin?: Origin;
}

export interface Evidence extends RiskItem {
  as_of?: string;
  ceg?: string;
  potencia_mw?: number;
  source: string;
  origin?: Origin;
  reference_date: string | null;
  evidencias: RiskItem["evidencias"] & { focos: Fire[] };
}

export interface CaseDetail extends CaseRow {
  can_edit: boolean;
  can_finish: boolean;
  evidence: Evidence;
  history: { id: number; actor: string; action: string; note: string; at: string; previous_evidence?: Evidence }[];
}
