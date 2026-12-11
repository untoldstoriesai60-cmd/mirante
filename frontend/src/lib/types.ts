export interface EntityType {
  key: string;
  label: string;
  description: string;
  icon: string;
  color: string;
  properties_schema: Record<string, { type: string; label?: string; required?: boolean; unit?: string }>;
  actions: string[];
  count: number;
}

export interface EntitySummary {
  id: string;
  type: string;
  name: string;
  description: string;
  properties: Record<string, unknown>;
  lat: number | null;
  lon: number | null;
  source: string;
  tags: string[];
}

export interface EntityDetail extends EntitySummary {
  type_label: string;
  updated_at: string | null;
  actions: string[];
  relations: { id: number; kind: string; direction: "in" | "out"; other_id: string; other_name: string | null }[];
  indicators: string[];
  events: { id: string; kind: string; title: string; occurred_at: string }[];
}

export interface CyElements {
  nodes: { data: { id: string; label: string; type: string; color: string } }[];
  edges: { data: { id: string; source: string; target: string; kind: string } }[];
}

export interface Connector {
  key: string;
  name: string;
  provider: string;
  description: string;
  homepage: string;
  license: string;
  category: string;
  status: "ready" | "requires_key" | "planned";
  params: Record<string, string>;
  schedule_hint: string;
  last_run: IngestRun | null;
  last_success: string | null;
  stale: boolean | null;
}

export interface IngestRun {
  id: number;
  connector: string;
  status: "queued" | "running" | "success" | "error";
  params: Record<string, unknown>;
  stats: Record<string, unknown>;
  message: string;
  triggered_by: string;
  started_at: string;
  finished_at: string | null;
}

export interface Kpi {
  key: string;
  label: string;
  unit: string;
  value: number;
  date: string;
  delta: number | null;
  source: string;
}

export interface Summary {
  counts: Record<string, number>;
  kpis: Kpi[];
  focos_por_uf: { uf: string; focos: number }[];
  ultimas_coletas: { id: number; connector: string; status: IngestRun["status"]; started_at: string; stats: Record<string, unknown> }[];
}

export interface RiskItem {
  id: string;
  name: string;
  type: string;
  lat: number;
  lon: number;
  score: number | null;
  nivel: string;
  componentes: Record<string, number>;
  evidencias: { focos_proximos: number; frp_total: number; sismos_proximos: { titulo: string; mag: number; dist_km: number }[]; eventos_naturais: { titulo: string; dist_km: number }[] };
}

export interface Agent {
  id: number;
  name: string;
  description: string;
  system_prompt: string;
  tools: string[];
  model: string | null;
}

export interface Status {
  database: { dialect: string; pgvector: boolean; age: boolean };
  llm: { online: boolean; models: string[]; chat_model: string; embed_model: string; chat_model_ready?: boolean; error?: string };
  auth_enabled: boolean;
  nodered_url: string;
  entity_counts: Record<string, number>;
}
