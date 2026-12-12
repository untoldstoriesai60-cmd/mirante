export const routes = {
  board: "/defesa/prontidao",
  graph: "/nucleo/continuidade",
  report: "/ia/relatorios",
};
export type View = keyof typeof routes;
export const titles = {
  board: "Prontidão institucional",
  graph: "Ontologia de continuidade",
  report: "Avaliar relatórios",
};
export const rooms = (project: number) => "/projects/" + project + "/readiness";
export const path = (view: View, project: number, room?: number, frame?: number, object?: string) =>
  routes[view] +
  "?project=" +
  project +
  (room ? "&sala=" + room : "") +
  (frame ? "&corte=" + frame : "") +
  (object ? "&objeto=" + encodeURIComponent(object) : "");
export const stateNames = { ok: "Coberto", gap: "Déficit", unknown: "Sem dado" };
export const statuses = { active: "Em andamento", paused: "Pausada", closed: "Encerrada" };
export const modeNames: Record<string, string> = {
  project: "Acompanhamento",
  health: "Saúde militar",
  industry: "Indústria estratégica",
};
export const verbs = {
  open: "Abriu a sala",
  ack: "Confirmou leitura",
  pause: "Pausou",
  resume: "Retomou",
  close: "Encerrou",
  advance: "Abriu novo corte",
  note: "Comentou",
  report: "Registrou relatório",
  review: "Revisou relatório",
};
export type Claim = { key: string; ref: string; state: keyof typeof stateNames; gap: number | null };
export type Fact = Claim & {
  name: string;
  unit: string;
  source: string;
  capacity: number | null;
  demand: number | null;
  twin?: number;
  sector?: string;
  version?: number;
  active?: boolean;
  measured?: string;
};
export type Frame = { number: number; at: string; label: string; message: string; rows: Fact[] };
export type Grade = {
  score: number;
  correct: number;
  total: number;
  checks: { key: string; errors: string[] }[];
  rule: string;
};
export type Log = {
  id: number;
  frame: number;
  author: string;
  at: string;
  kind: keyof typeof verbs;
  text?: string;
  ref?: string;
  report?: number;
  decision?: "accepted" | "returned";
  independent?: boolean;
  rows?: Claim[];
  evaluation?: Grade;
};
export type Graph = {
  nodes: { id: string; kind: string; label: string }[];
  links: { start: string; verb: string; end: string }[];
};
export type Room = {
  id: number;
  version: number;
  title: string;
  owner: string;
  at: string;
  status: keyof typeof statuses;
  mode: string;
};
export type Index = { items: Room[]; more: boolean; scenarios: Record<string, string> };
export type Access = { me: string; owner_controls: boolean; writable: boolean; independent: boolean };
export type Desk = Room &
  Access & { frames: Frame[]; limit: number; events: Log[]; graphs: Graph[]; types: Record<string, string> };
export type Context = {
  room: Desk;
  project: number;
  frame: Frame;
  events: Log[];
  active: boolean;
  busy: boolean;
  post: (verb: string, payload?: object) => Promise<boolean>;
  go: (view: View, object?: string) => string;
};
export const count = (v: number | null) => (v === null ? "ND" : v.toLocaleString("pt-BR"));
export const errorLabel = (e: unknown) =>
  e instanceof Error && !e.message.startsWith("[") ? e.message : "Confira os campos e a referência do corte.";
export function brief(room: Desk, frame: Frame, report: Log, review?: Log) {
  const result = report.evaluation!;
  return [
    "MIRANTE · PRONTIDÃO INSTITUCIONAL",
    room.mode === "project" ? "ACOMPANHAMENTO DO PROJETO" : "EXERCÍCIO FICTÍCIO",
    room.title + " · Sala #" + room.id + " · Corte " + frame.number + " · " + frame.label,
    frame.at + " · " + frame.message,
    "Relatório #" + report.id + " · " + report.author + " · " + report.at,
    "Conferência " + result.rule + " · " + result.correct + " de " + result.total + " serviços consistentes",
    review
      ? (review.decision === "accepted" ? "Aceito" : "Devolvido") +
        " por " +
        review.author +
        " · " +
        review.at +
        " · " +
        (review.independent ? "Revisão independente" : "Conferência individual") +
        " · " +
        review.text
      : "Sem parecer humano",
    "",
    ...frame.rows.flatMap((f, i) => {
      const row = report.rows?.find((r) => r.key === f.key);
      return [
        f.ref + " · " + f.name + " · " + f.unit + " · " + f.source + (f.measured ? " · " + f.measured : ""),
        "Base · Capacidade " +
          count(f.capacity) +
          " · Demanda " +
          count(f.demand) +
          " · Falta " +
          count(f.gap),
        row
          ? "Relato · " + row.ref + " · " + stateNames[row.state] + " · Falta " + count(row.gap)
          : "Sem conclusão",
        result.checks[i].errors.join(" · ") || "Conferido",
        "",
      ];
    }),
    "ND indica ausência de dado. A nota verifica consistência com o corte. Não autentica as fontes.",
  ].join("\n");
}
