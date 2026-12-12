import type { CaseRow } from "./cases";

export type Step =
  | { type: "collect"; connector: string; params: Record<string, string> }
  | { type: "quality"; minimum: number }
  | { type: "threshold"; indicator: string; entity: string; op: ">=" | "<="; value: number }
  | { type: "approval"; note: string }
  | { type: "claim"; minimum: number };
export const stepNames = {
  collect: "Coletar dados", quality: "Verificar lote", threshold: "Testar indicador",
  approval: "Solicitar aprovação", claim: "Propor atribuição de caso",
};
export const widgetNames = {
  summary: "Resumo do projeto", cases: "Casos em aberto", chart: "Série temporal",
  runs: "Coletas recentes", decisions: "Aprovações pendentes", risk: "Exposição de ativos",
};
export type Widget = { type: keyof typeof widgetNames; wide?: boolean; indicator?: string; entity?: string };
export type ViewKind = "dashboard" | "pipeline" | "application";
export interface View<T> {
  id: number; name: string; kind: ViewKind | "territory"; shared: boolean; owner: string; version: number; items: T[]; can_edit: boolean;
}
export interface Editor<T> {
  items: T[]; change: (items: T[]) => void; editing: boolean;
}
export interface SeriesInfo { key: string; label: string; source: string; unit: string }
export const runLabels = {
  running: "Em execução", success: "Concluído", pending: "Aguardando aprovação",
  rejected: "Recusado", blocked: "Condição não atendida", error: "Falha",
};
interface Proposal { note: string; case?: CaseRow }
export interface Execution {
  id: number; name: string; actor: string; version: number; status: keyof typeof runLabels;
  started_at: string; steps: Step[]; batch_id?: number; can_decide: boolean; proposal?: Proposal;
  history: { step: number; detail: string; at: string; batch_id?: number; actor?: string; note?: string;
    proposal?: Proposal; indicator?: string; entity?: string }[];
}

export function move<T>(items: T[], from: number, to: number) {
  const next = [...items];
  next.splice(to, 0, ...next.splice(from, 1));
  return next;
}
