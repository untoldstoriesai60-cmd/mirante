import { download } from "./solutions";
import type { Project } from "./cases";
import { ApiError } from "./api";
export const base = (project: number) => "/projects/" + project + "/research";
export const path = (project: number, study?: number, lab = false) =>
  (lab ? "/ia/laboratorio" : "/nucleo/precos") + "?project=" + project + (study ? "&estudo=" + study : "");
export const money = (value: string) => {
  const [whole, fraction = ""] = value.split(".");
  return (
    "R$ " + whole.replace(/\B(?=(\d{3})+(?!\d))/g, ".") + "," + fraction.replace(/0+$/, "").padEnd(2, "0")
  );
};
export const failure = (err: unknown) =>
  err instanceof ApiError && err.status === 422 && err.message.startsWith("[")
    ? "Confira os campos. Use um intervalo de até 366 dias, quantidades válidas e justificativas completas."
    : String(err);
export const options = {
  rules: "Regras PT-BR",
  ollama: "Ollama · básico",
  guided: "Híbrido · regras + Ollama",
};
export type Engine = keyof typeof options;
export type Test = { question: string; expected: string };
export type Source = {
  code: string;
  description: string;
  start: string;
  end: string;
  uf: string;
  fingerprint: string;
};
export type Entry = { id: number; at: string; author: string };
export type Index = {
  samples: (Source & { key: string })[];
  intents: Record<string, string>;
  examples: Test[];
  challenge: Test[];
  states: Record<string, string>;
  reasons: Record<string, string>;
};
export type Props = { project: Project; catalog: Index };
export type Listing<T> = { items: T[]; more: boolean };
export type Item = {
  id: string;
  item: string;
  purchase: string;
  date: string;
  result: string | null;
  pack: string;
  city: string;
  location: string;
  office: string;
  uasg: string;
  price: string;
  quantity: string;
  issue: string;
};
export type Batch = Source & {
  fetched: string;
  urls: string[];
  hashes: string[];
  packs: Record<string, number>;
  rows: Item[];
};
export type Filters = {
  source: string;
  fingerprint: string;
  pack: string;
  city: string;
  minimum: number;
  maximum: number | null;
  quantity: number;
  excluded: Record<string, string>;
};
export type Result = {
  summary: null | {
    low: string;
    high: string;
    median: string;
    mean: string;
    total: string;
    sensitivity?: { by_item: string; without_one: [string, string] | null };
  };
  included: number;
  count: number;
  counts: Record<string, number>;
  reasons: Record<string, string>;
  warnings: string[];
  points: { price: string; purchase: string; ids: string[] }[];
  method: string;
};
export type Study = Source & Entry & { digest: string; median: string; pack: string; count: number };
export type Saved = Study & { payload: { batch: Batch; analysis: Result; filters: Filters; note: string } };
export type Answer = Test & {
  engine: Engine;
  mode: string;
  model: string;
  context: string;
  intent: string;
  text: string;
  references: string[];
  reference_count: number;
  passed: boolean;
};
export type Trial = Entry & {
  study: number;
  digest: string;
  score: number;
  total: number;
  suite: string;
  model: string;
};
export type Run = Trial & {
  payload: { cases: Test[]; rows: Answer[]; version: string; engine: Engine; configuration: string };
};
export const shortName = (name: string) => name.split(",")[0].trim().toLocaleLowerCase("pt-BR");
export const material = (s: Source) => s.code + " · " + shortName(s.description) + " · " + s.uf;
export const saveFile = (name: string, object: unknown) =>
  download("mirante-" + name + ".json", JSON.stringify(object, null, 2));
export function exportLedger(batch: Batch, a: Result, f: Filters, reasons: Index["reasons"]) {
  const encode = (x: string) => '"' + (/^[\s]*[=+@\-]/.test(x) ? "'" : "") + x.replaceAll('"', '""') + '"';
  const price = new Map(a.points.map((p) => [p.purchase, p.price]));
  const rows = batch.rows.map((r) =>
    [
      batch.code,
      batch.uf,
      r.date,
      r.result || "",
      r.item,
      r.id,
      r.city,
      r.location,
      r.uasg,
      r.office,
      r.pack,
      r.quantity.replace(".", ","),
      r.price.replace(".", ","),
      reasons[a.reasons[r.id]] || "Incluída",
      f.excluded[r.id] || "",
      a.warnings.includes(r.id) ? "Revisar" : "",
      !a.reasons[r.id] ? price.get(r.purchase)?.replace(".", ",") || "" : "",
      batch.fingerprint,
    ]
      .map(encode)
      .join(";"),
  );
  download(
    "mirante-catmat-" + batch.code + ".csv",
    "\uFEFFcatmat;uf;compra;resultado;id_compra_item;id_item;ibge;municipio;uasg;orgao;apresentacao;quantidade;preco_unitario;tratamento;justificativa;alerta;mediana_compra;sha256_lote\r\n" +
      rows.join("\r\n"),
    "text/csv;charset=utf-8",
  );
}
