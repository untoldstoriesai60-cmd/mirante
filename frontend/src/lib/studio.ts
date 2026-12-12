export interface Profile {
  kind: "company" | "asset";
  name: string;
  lat: number;
  lon: number;
  radius: number;
  capacity: string;
  uf: string;
  company?: number | null;
}
export interface Facility extends Profile {
  id: number;
  version: number;
}
export interface Monitor {
  id: number;
  name: string;
  owner: string;
  active: boolean;
  checked_at: string;
  error: string;
  rule: {
    minimum: number;
    indicator: string;
    entity: string;
    term: string;
    facility?: number;
    scope?: { uf?: string; kind?: string; start?: string; end?: string; days?: number };
  };
}
export const status = {
  open: "Aberto",
  seen: "Em análise",
  closed: "Encerrado",
  base: "Referência",
  info: "Informativo",
};
export interface Revision {
  id: number;
  watch_id: number;
  sequence: number;
  at: string;
  version: number;
  status: keyof typeof status;
  total: number;
  added: number;
  removed: number;
  changed: number;
  priority: string | null;
  history: { status: keyof typeof status; note: string; by: string; at: string }[];
  area?: Pick<Profile, "name" | "lat" | "lon" | "radius">;
}
export interface Entry {
  title: string;
  at?: string;
  url?: string;
  value?: number;
  status?: string;
  deadline?: string;
  city?: string;
  distance?: number;
  lat?: number;
  lon?: number;
  source?: string;
}
export const differences = { base: "Referência", added: "Entrada", removed: "Saída", changed: "Alteração" };
export interface Comparison {
  revision: Revision;
  previous?: Revision;
  total: number;
  items: { key: string; kind: keyof typeof differences; before?: Entry; after?: Entry }[];
}
export const root = (id: number) => `/projects/${id}`;
export const link = (id: number, extra = "") => `/nucleo/monitores?project=${id}${extra}`;
