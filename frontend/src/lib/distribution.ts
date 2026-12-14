import { api } from "./api";

export type NodeId = "canoas" | "caxias" | "santa_cruz";
export type PlanKey = "aguardar" | "serra" | "vale" | "rede";
export type Inputs = {
  pedidos: number; parada_h: number; estoque_pct: number; atraso_h: number;
  caxias: boolean; santa_cruz: boolean;
};
type Hour = {
  hora: number; entregues: number; por_cd: Record<NodeId, number>;
  pendentes: number; em_transito: number; sem_expedir: number;
};
type Identity = { id: PlanKey; nome: string };
export type Choice = Identity & {
  viavel: true; custo: number; fim_h: number | null; pendentes_24h: number; pendentes_72h: number; serie: Hour[];
};
type Hub = { nome: string; capacidade: number; estoque: number; preparo_h: number;
  transito_h: number; fixo: number; unitario: number; disponivel: boolean };
export type Study = {
  parametros: Inputs; centros: Record<NodeId, Hub>; planos: (Choice | (Identity & { viavel: false }))[];
  sugerido: PlanKey; versao: string; revisao: string; horizonte_h: number; prazo_h: number;
  sensibilidade: { parada_h: number; atraso_h: number; pendentes_24h: number; custo: number; sugerido: PlanKey }[];
};
export type Advice = { origem: string; modelo: string | null; ferramenta: string; analise: string; resposta: string; proposta: Inputs | null };
export type Entry = { id: number; em: string; plano: PlanKey };
export type Decision = Entry & { autor: string; motivo: string; estudo: Study };
export const num = (n: number) => n.toLocaleString("pt-BR");
export const cost = (n: number) => "R$ " + num(n);
export const formatTime = (s: string) => new Date(s).toLocaleString("pt-BR", { dateStyle: "short", timeStyle: "short" });
const base = "/distribuicao";
export const exercise = {
  example: () => api.get<Study>(base + "/exemplo"),
  run: (parametros: Inputs) => api.post<Study>(base + "/simular", { parametros }),
  ask: (parametros: Inputs, pergunta: string) => api.post<Advice>(base + "/consultar", { parametros, pergunta }),
  record: (study: Study, plano: PlanKey, motivo: string) => api.post<Decision>(base + "/decisoes",
    { parametros: study.parametros, revisao: study.revisao, plano, motivo }),
  list: () => api.get<Entry[]>(base + "/decisoes"),
  detail: (key: number) => api.get<Decision>(base + "/decisoes/" + key),
};
