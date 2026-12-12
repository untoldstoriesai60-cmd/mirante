export type Source =
  "saude" | "agro" | "industria" | "governo" | "ambiental" | "logistica" | "energia" | "none";
export type Action = "measure" | "pause" | "resume" | "transfer";
export interface Solution {
  format: string;
  name: string;
  key: string;
  unit: string;
  object: string;
  capacity: string;
  demand: string;
  description: string;
  guide: string;
  source: Source;
  actions: Action[];
  exercise?: {
    capacity: number;
    demand: number;
    days: number;
    growth: number;
    addition: number;
    start: number;
  } | null;
  items: { type: string }[];
}
export interface Package {
  manifest: Solution;
  owner: string | null;
}
export interface Twin {
  id: number;
  version: number;
  name: string;
  sector: string;
  active: boolean;
  capacity: number;
  demand: number;
  updated_at: string;
  context: { unit: string; uf: string; entity?: string; facility?: number; origin?: string; source?: string };
}
export interface Forecast {
  base: Twin;
  inputs: { growth: number; outage: number; days: number; addition: number; start: number; name: string };
  days: { day: number; capacity: number; demand: number; gap: number; baseline_gap: number }[];
  baseline: number;
  critical: number;
  peak: number;
}
export interface Changes {
  before: Twin[];
  after: Twin[];
}
export interface Log extends Partial<Changes> {
  id: number;
  at: string;
  actor: string;
  kind: Action | "created" | "scenario";
  note: string;
  scenario?: Forecast;
}
export const url = (project: number, key = "", twin?: number) =>
  "/solucoes?project=" + project + (key ? "&setor=" + key : "") + (twin ? "&twin=" + twin : "");
export function download(name: string, content: string, type = "application/json") {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([content], { type }));
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 2000);
}
export const commands = {
  measure: "Atualizar medição",
  transfer: "Redistribuir demanda",
  pause: "Pausar operação",
  resume: "Retomar operação",
  created: "Cadastro",
  scenario: "Cenário",
};
export const effective = (t: Twin) => (t.active ? t.capacity : 0);
