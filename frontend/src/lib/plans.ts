import type { City, Summary } from "./municipal";
import type { Entry } from "./studio";

export const stages = { open: "A fazer", doing: "Em andamento", review: "Em revisão", done: "Concluídas" };
export const colors = { open: "#000000", doing: "#dfb869", review: "#bc99f4", done: "#59d6b7" };
export const priorities = { normal: "Normal", high: "Alta", urgent: "Urgente" };
export const origins = {
  municipality: "Atlas municipal",
  monitor: "Monitor",
  twin: "Gêmeo digital",
  manual: "Manual",
  study: "Pesquisa de preços",
};
export const moves = {
  open: { doing: "Iniciar" },
  doing: { review: "Enviar à revisão" },
  review: { doing: "Devolver", done: "Concluir" },
  done: { doing: "Reabrir" },
};
export const verbs = {
  create: "Criou a ação",
  move: "Mudou a etapa",
  schedule: "Replanejou",
  comment: "Comentou",
};
export type Stage = keyof typeof stages;
export type Counts = Record<Stage | "late", number>;
export interface Row {
  id: number;
  title: string;
  priority: keyof typeof priorities;
  state: Stage;
  kind: keyof typeof origins;
  due: string;
  assignee: string;
  late: boolean;
  version: number;
}
export interface Agenda {
  counts: Counts;
  upcoming: Row[];
}
export interface Board {
  counts: Counts;
  items: Row[];
  today: string;
  people: string[];
  more: boolean;
}
export type Evidence =
  | { kind: "manual" }
  | { kind: "study"; id: number; code: string; pack: string; count: number; median: string; digest: string; note: string }
  | { kind: "municipality"; code: string; city: City; region: Summary; edition: string }
  | {
      kind: "twin";
      id: number;
      version: number;
      name: string;
      sector: string;
      capacity: number;
      demand: number;
      active: boolean;
      updated: string;
    }
  | {
      kind: "monitor";
      monitor: number;
      name: string;
      record: string;
      revision: number;
      previous: number;
      before?: Entry;
      after?: Entry;
      start: string;
      end: string;
      first: number;
      last: number;
    };
export interface Detail extends Row {
  source: Evidence;
  history: (Pick<Row, "state" | "assignee" | "priority" | "due"> & {
    actor: string;
    at: string;
    action: keyof typeof verbs;
    note: string;
  })[];
}
export function fromParams(p: URLSearchParams) {
  if (p.has("estudo")) return { kind: "study", id: Number(p.get("estudo")) };
  if (p.has("municipio")) return { kind: "municipality", code: p.get("municipio") };
  if (p.has("unidade")) return { kind: "twin", id: Number(p.get("unidade")), version: Number(p.get("versao")) };
  if (p.has("revisao"))
    return {
      kind: "monitor",
      revision: Number(p.get("revisao")),
      previous: Number(p.get("anterior")),
      record: p.get("registro"),
    };
  if (p.has("nova")) return { kind: "manual" };
  return null;
}
export const planPath = (project: number, item?: number) =>
  "/nucleo/acoes?project=" + project + (item ? "&item=" + item : "");
export const changesPath = (project: number, rev: number, before: number, key: string) =>
  planPath(project) + "&revisao=" + rev + "&anterior=" + before + "&registro=" + encodeURIComponent(key);
