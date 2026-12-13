import { api } from "./api";

// --------------------------------------------------------------------------- identidade e investigação
export interface EntitySide {
  id: string; name: string; type: string | null; properties: Record<string, unknown>; source: string | null;
  markings: string[]; redacted?: boolean;
}

export interface Candidate {
  id: number; score: number; method: string; features: Record<string, unknown>; status: string;
  left: EntitySide; right: EntitySide; decided_by: string | null; decided_at: string | null; note: string | null;
  history: { em?: string; por?: string; acao?: string; nota?: string }[]; version: number;
}

export interface EntitySummary {
  id: string; name: string; type: string; lat: number | null; lon: number | null;
  properties: Record<string, unknown>; markings: string[]; redacted?: boolean;
}

export interface AroundResult {
  groups: { kind: string; direction: "saida" | "entrada"; type: string; type_label: string; count: number }[];
  nodes: EntitySummary[];
  edges: { id: number; source: string; target: string; kind: string; valid_from: string | null; valid_to: string | null }[];
}

export interface Flag { tipo: string; gravidade: "alta" | "media" | "baixa"; texto: string; contrato?: string }

export interface Dossier {
  entity: EntitySummary & { description: string | null; source: string | null; type_label: string; updated_at: string | null };
  resolved: { canonical: string; members: string[]; properties: Record<string, { value: unknown; from: string }> };
  identifiers: { scheme: string; label: string; value: string; entity_id: string; source: string }[];
  relations: Record<string, {
    relation_id: number; direction: string; valid_from: string | null; valid_to: string | null;
    properties: Record<string, unknown>; source: string | null; other: EntitySummary;
  }[]>;
  contracts: { count: number; total: number; by_counterpart: { id: string; name: string; total: number }[] };
  sanctions: Record<string, unknown>[];
  flags: Flag[];
  events: { id: string; kind: string; title: string; at: string | null; url: string | null }[];
  tracks: { id: string; label: string; kind: string; last_t: string | null }[];
  timeline: { date: string; kind: string; label: string }[];
  provenance: { run_id: number | null; source: string; url: string | null; collected_at: string | null; fact_date: string | null }[];
  generated_at: string;
}

export const investigation = {
  schemes: () => api.get<Record<string, string>>("/identidade/esquemas"),
  lookup: (esquema: string, valor: string) =>
    api.get<{ entity_id: string; canonical: string }>("/identidade/buscar", { esquema, valor }),
  addIdentifier: (id: string, scheme: string, value: string) =>
    api.post<{ entity_id: string; conflict: boolean }>(`/entidades/${encodeURIComponent(id)}/identificadores`, { scheme, value }),
  candidates: (status = "pending", tipo?: string) => api.get<Candidate[]>("/resolucao/candidatos", { status, tipo }),
  scan: (type: string, threshold: number) =>
    api.post<Record<string, number>>("/resolucao/varrer", { type, threshold }),
  decide: (id: number, body: { accept: boolean; note: string; version: number; canonical?: string }) =>
    api.post<Candidate>(`/resolucao/${id}/decidir`, body),
  undo: (id: number, body: { note: string; version: number }) => api.post<Candidate>(`/resolucao/${id}/desfazer`, body),
  around: (ids: string[], opts: { kinds?: string[]; types?: string[]; at?: string; expand?: boolean } = {}) =>
    api.post<AroundResult>("/search-around", { ids, ...opts }),
  path: (a: string, b: string) => api.get<{ path: { id: string; name: string; via: string | null }[] }>(
    "/investigacao/caminho", { a, b }),
  dossier: (id: string) => api.get<Dossier>(`/dossie/${encodeURIComponent(id)}`),
  searchEntities: (q: string, type?: string) =>
    api.get<{ items: { id: string; name: string; type: string }[]; total: number }>("/entities", { q, type, limit: 20 }),
  types: () => api.get<{ key: string; label: string }[]>("/ontology/types"),
};

// --------------------------------------------------------------------------- lake
export interface Dataset {
  name: string; description: string; markings: string[]; schema: { name: string; type: string }[];
  checks: Record<string, unknown>[]; primary_key: string | null; created_by: string; updated_at: string | null;
  transactions: number; last_tx: number | null; rows_last_tx: number;
}

export interface Transaction {
  id: number; dataset: string; kind: string; rows: number; status: string; files: number;
  origin: Record<string, unknown>; checks: { name: string; kind: string; ok: boolean; detail: string; blocking?: boolean }[];
  created_by: string; message: string | null; created_at: string | null;
}

export interface Transform {
  name: string; description: string; sql: string; inputs: string[]; output: string; mode: string;
  last_inputs: Record<string, number>; created_by: string; updated_at: string | null;
}

export interface Table { columns: string[]; rows: unknown[][] }

export interface LineageGraph {
  nodes: { id: string; kind: "dataset" | "transform" | "fonte" | "objeto"; label: string; [k: string]: unknown }[];
  edges: { source: string; target: string }[];
}

export interface ObjectBinding {
  id: number; type_key: string; dataset: string; id_prefix: string; pk_column: string; title_column: string;
  property_map: Record<string, string>; identifier_map: Record<string, string>; markings: string[];
  last_tx?: number | null; [k: string]: unknown;
}

export const lake = {
  datasets: () => api.get<Dataset[]>("/lake/datasets"),
  dataset: (name: string) => api.get<Dataset & { history: Transaction[] }>(`/lake/datasets/${name}`),
  create: (body: { name: string; description?: string; markings?: string[]; primary_key?: string | null }) =>
    api.post<Dataset>("/lake/datasets", body),
  patch: (name: string, body: Partial<Pick<Dataset, "description" | "checks" | "primary_key" | "markings">>) =>
    api.patch<Dataset>(`/lake/datasets/${name}`, body),
  preview: (name: string, at?: number) => api.get<Table>(`/lake/datasets/${name}/previa`, { limit: 200, at }),
  upload: (name: string, body: {
    filename: string; content_base64: string; kind: "APPEND" | "SNAPSHOT"; delimiter?: string; encoding?: string;
    header?: boolean; layout?: string;
  }) => api.post<Transaction>(`/lake/datasets/${name}/enviar`, body),
  erase: (name: string, where: string, reason: string) => api.post<Transaction>(`/lake/datasets/${name}/apagar`, { where, reason }),
  drop: (name: string) => api.del<void>(`/lake/datasets/${name}`),
  query: (sql: string, at?: Record<string, number>) => api.post<Table>("/lake/consulta", { sql, limit: 1000, at }),
  transforms: () => api.get<Transform[]>("/lake/transforms"),
  saveTransform: (body: { name: string; sql: string; inputs: string[]; output: string; mode: string; description?: string }) =>
    api.post<Transform>("/lake/transforms", body),
  runTransform: (name: string) => api.post<Transaction>(`/lake/transforms/${name}/executar`),
  lineage: () => api.get<LineageGraph>("/lake/linhagem"),
  column: (dataset: string, column: string) => api.get<{
    upstream: { dataset: string; column: string; transform: string }[];
    downstream: { dataset: string; column: string; transform: string }[];
  }>("/lake/linhagem/coluna", { dataset, column }),
  bindings: () => api.get<{ objetos: ObjectBinding[]; vinculos: Record<string, unknown>[] }>("/ontologia/vinculos-dados"),
  saveObjectBinding: (body: Record<string, unknown>) => api.post<ObjectBinding>("/ontologia/vinculos-dados/objetos", body),
  materializeObjects: (id: number) => api.post<Record<string, number>>(`/ontologia/vinculos-dados/objetos/${id}/materializar`),
  saveLinkBinding: (body: Record<string, unknown>) => api.post<Record<string, unknown>>("/ontologia/vinculos-dados/vinculos", body),
  materializeLinks: (id: number) => api.post<Record<string, number>>(`/ontologia/vinculos-dados/vinculos/${id}/materializar`),
};

// --------------------------------------------------------------------------- fontes
export interface Source {
  name: string; kind: "sql" | "rest" | "pasta" | "envio"; description: string; dataset: string; mode: string;
  config: Record<string, unknown>; cursor: Record<string, unknown>; files_processed: number; markings: string[];
  schedule_minutes: number | null; last_sync_at: string | null; last_status: string | null; last_message: string | null;
  created_by: string; push_url: string | null; token?: string;
}

export const sources = {
  list: () => api.get<{ fontes: Source[]; conexoes: { name: string; kind: string; driver: string }[] }>("/fontes"),
  create: (body: Record<string, unknown>) => api.post<Source>("/fontes", body),
  sync: (name: string) => api.post<{ fonte: Source; transacoes: Transaction[] }>(`/fontes/${name}/sincronizar`),
  remove: (name: string) => api.del<void>(`/fontes/${name}`),
};

// --------------------------------------------------------------------------- ações
export interface ActionParam {
  key: string; label?: string; type: "string" | "number" | "integer" | "boolean" | "date" | "enum" | "object";
  required?: boolean; options?: string[]; object_type?: string; default?: unknown; description?: string;
}

export interface ActionType {
  key: string; label: string; description: string; target_type: string | null; parameters: ActionParam[];
  criteria: Record<string, unknown>[]; rules: Record<string, unknown>[]; writeback: string | null;
  requires_justification: boolean; version: number; created_by: string; updated_at: string | null;
}

export interface ActionLogItem {
  id: number; action: string; version: number; user: string; at: string; parameters: Record<string, unknown>;
  edited: string[]; writeback: Record<string, unknown> | null; justification: string;
}

export const actions = {
  list: () => api.get<ActionType[]>("/acoes"),
  save: (body: unknown) => api.post<ActionType>("/acoes", body),
  validate: (key: string, parameters: Record<string, unknown>) =>
    api.post<{ ok: boolean; falhas: string[] }>(`/acoes/${key}/validar`, { parameters }),
  submit: (key: string, parameters: Record<string, unknown>, justification: string) =>
    api.post<{ log_id: number; edited: string[]; result: unknown; writeback: unknown }>(`/acoes/${key}/enviar`, { parameters, justification }),
  log: (acao?: string) => api.get<ActionLogItem[]>("/acoes/registro", { acao }),
};

// --------------------------------------------------------------------------- governança
export interface MarkingInfo {
  key: string; label: string; description: string; category: string; level: number; color: string | null;
  requires_checkpoint: boolean; granted: boolean; objects: number;
}

export interface CheckpointInfo {
  id: number; username: string; marking: string; purpose: string; purpose_label: string; legal_basis: string;
  legal_basis_label: string; justification: string; reference: string; created_at: string; expires_at: string;
  revoked: boolean; active: boolean;
}

export interface RetentionPolicy {
  id: number; name: string; target: "entidade" | "acesso" | "trilha"; type_key: string | null; marking: string | null;
  days: number; action: "anonimizar" | "excluir"; created_by: string; last_run_at: string | null;
  last_result: Record<string, unknown> | null;
}

export const governance = {
  markings: () => api.get<{
    markings: MarkingInfo[]; purposes: Record<string, string>; legal_bases: Record<string, string>;
    me: { username: string; level: number; controls: string[]; unrestricted: boolean };
  }>("/governanca/marcacoes"),
  grants: () => api.get<{ username: string; marking: string; granted_by: string; granted_at: string; justification: string }[]>(
    "/governanca/habilitacoes"),
  grant: (body: { username: string; marking: string; justification: string }) => api.post("/governanca/habilitacoes", body),
  revoke: (username: string, marking: string) =>
    api.del(`/governanca/habilitacoes/${encodeURIComponent(username)}/${encodeURIComponent(marking)}`),
  checkpoints: (mine = true) => api.get<CheckpointInfo[]>("/governanca/checkpoints", { mine }),
  closeCheckpoint: (id: number) => api.post(`/governanca/checkpoints/${id}/encerrar`),
  accesses: (params: { entity_id?: string; username?: string } = {}) => api.get<{
    id: number; at: string; username: string; entity_id: string; action: string; detail: string;
    purpose: string | null; justification: string | null;
  }[]>("/governanca/acessos", params),
  subject: (id: string) => api.get<Record<string, unknown>>(`/governanca/titular/${encodeURIComponent(id)}`),
  policies: () => api.get<RetentionPolicy[]>("/governanca/retencao"),
  createPolicy: (body: Omit<RetentionPolicy, "id" | "created_by" | "last_run_at" | "last_result">) =>
    api.post<RetentionPolicy>("/governanca/retencao", body),
  applyPolicy: (id: number) => api.post<Record<string, unknown>>(`/governanca/retencao/${id}/aplicar`),
  setMarkings: (id: string, markings: string[], justification: string) =>
    api.put<{ id: string; markings: string[] }>(`/governanca/entidades/${encodeURIComponent(id)}/marcacoes`, { markings, justification }),
};

export const errorText = (e: unknown) => (e instanceof Error ? e.message : String(e));

export function fmtDateTime(v: string | null | undefined): string {
  if (!v) return "—";
  const d = new Date(v);
  return Number.isNaN(d.getTime()) ? v : d.toLocaleString("pt-BR", { dateStyle: "short", timeStyle: "short" });
}

export function fmtMoney(v: number | null | undefined): string {
  return v == null ? "—" : v.toLocaleString("pt-BR", { style: "currency", currency: "BRL", maximumFractionDigits: 0 });
}

export function toBase64(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result).split(",", 2)[1] ?? "");
    reader.onerror = () => reject(reader.error);
    reader.readAsDataURL(file);
  });
}
