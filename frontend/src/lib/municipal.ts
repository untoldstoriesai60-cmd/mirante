import { fmt, fmtInt } from "./format";

export const measures = {
  basic10k: "UBS por 10 mil hab.",
  hospitals100k: "Hospitais por 100 mil hab.",
  population: "População em 2026",
  growth: "Variação populacional (%)",
  hospitals: "Hospitais",
  basic: "Centros de saúde e UBS",
  units: "Estabelecimentos",
};
export const rules = {
  all: "Todos os municípios",
  none: "Sem hospital no recorte",
  below: "Taxa de UBS abaixo da UF",
  growing: "População em crescimento",
};
export type Metric = keyof typeof measures;
export type Rule = keyof typeof rules;
export type Numbers = Record<Metric, number> & { previous: number };
export type City = Numbers & {
  id: string;
  name: string;
  uf: string;
  region: string;
  regionName: string;
  general: number;
  specialized: number;
};
export type Summary = Numbers & { count: number; without: number };
export interface Territory {
  uf: string;
  edition: string;
  rows: City[];
  country: Summary;
  total: Summary;
  regions: Record<string, Summary>;
}
export type Boundaries = GeoJSON.FeatureCollection<GeoJSON.Polygon | GeoJSON.MultiPolygon, { id: string }>;
export interface Criteria {
  uf: string;
  regiao: string;
  medida: Metric;
  regra: Rule;
  min: number;
}
export const normalize = (s: string) =>
  s
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .trim();
export function label(k: Metric, v: number) {
  if (k === "growth") return (v > 0 ? "+" : "") + fmt(v, 2) + "%";
  return k === "basic10k" || k === "hospitals100k" ? fmt(v, 3) : fmtInt(v);
}
export function select(data: Territory, c: Criteria) {
  return data.rows.filter(
    (r) =>
      (!c.regiao || r.region === c.regiao) &&
      r.population >= c.min &&
      (c.regra === "all" ||
        (c.regra === "none" && r.hospitals === 0) ||
        (c.regra === "below" && r.basic * data.total.population < data.total.basic * r.population) ||
        (c.regra === "growing" && r.population > r.previous)),
  );
}
export function criteria(params: URLSearchParams): Criteria {
  const key = params.get("medida") as Metric;
  const rule = params.get("regra") as Rule;
  const min = Number(params.get("min") || 0);
  return {
    uf: params.get("uf")?.toUpperCase() || "PA",
    regiao: params.get("regiao") || "",
    medida: Object.hasOwn(measures, key) ? key : "basic10k",
    regra: Object.hasOwn(rules, rule) ? rule : "all",
    min: Number.isSafeInteger(min) && min > 0 ? min : 0,
  };
}

export function asCSV(rows: City[]) {
  const fields = [
    "id",
    "name",
    "uf",
    "region",
    "regionName",
    "previous",
    "population",
    "growth",
    "units",
    "hospitals",
    "general",
    "specialized",
    "hospitals100k",
    "basic",
    "basic10k",
  ] as const;
  const header =
    "codigo_ibge;municipio;uf;codigo_regiao_imediata;regiao_imediata;pop_2025;pop_2026;variacao_percentual;estabelecimentos_202604;hospitais_202604;gerais;especializados;hospitais_100mil;centros_ubs_202604;centros_ubs_10mil";
  return (
    "\uFEFF" +
    [
      header,
      ...rows.map((row) =>
        fields
          .map((k) => {
            const v = row[k];
            return typeof v === "number" ? String(v).replace(".", ",") : '"' + v.replace(/"/g, '""') + '"';
          })
          .join(";"),
      ),
    ].join("\r\n")
  );
}
export function asGeo(geo: Boundaries, rows: City[], edition: string) {
  const ids = new Map(rows.map((r) => [r.id, r]));
  return JSON.stringify({
    type: "FeatureCollection",
    features: geo.features
      .filter((f) => ids.has(f.properties.id))
      .map((f) => ({ ...f, properties: { ...ids.get(f.properties.id), edition } })),
  });
}
const counts = {
  population: "População de referência",
  previous: "População anterior",
  units: "Estabelecimentos",
  general: "Hospitais gerais",
  specialized: "Hospitais especializados",
  basic: "Centros de saúde e UBS",
};
type Counts = Pick<City, keyof typeof counts>;
const fields = Object.keys(counts) as (keyof Counts)[];
type Values = Record<string, Counts>;
export type Snapshot = {
  edition: string;
  criteria: Criteria;
  ids: string[];
} & (
  | { format: "mirante.municipios/v1"; values?: undefined }
  | { format: "mirante.municipios/v2"; values: Values }
);

function validValues(values: unknown, ids: string[]): values is Values {
  if (
    !values ||
    typeof values !== "object" ||
    Array.isArray(values) ||
    Object.keys(values).length !== ids.length
  )
    return false;
  return ids.every((id) => {
    const item = (values as Record<string, unknown>)[id];
    if (!item || typeof item !== "object" || Array.isArray(item)) return false;
    const v = item as Counts;
    return (
      fields.every((k) => Number.isSafeInteger(v[k]) && v[k] >= 0 && v[k] <= 250000000) &&
      v.previous > 0 &&
      v.population > 0 &&
      v.general + v.specialized + v.basic <= v.units
    );
  });
}

export function compareValues(rows: City[], values: Values) {
  return rows.flatMap(({ id, name, ...city }) => {
    const saved = values[id];
    if (!saved) return [];
    return fields
      .filter((k) => saved[k] !== city[k])
      .map((k) => ({
        id,
        name,
        field: counts[k],
        saved: saved[k],
        current: city[k],
        delta: city[k] - saved[k],
      }));
  });
}

export function differencesCSV(changes: ReturnType<typeof compareValues>) {
  return (
    "\uFEFF" +
    [
      "codigo_ibge;municipio;indicador;arquivo;referencia_local;diferenca",
      ...changes.map((r) =>
        [r.id, '"' + r.name.replace(/"/g, '""') + '"', r.field, r.saved, r.current, r.delta].join(";"),
      ),
    ].join("\r\n")
  );
}
export function snapshot(data: Territory, c: Criteria, rows: City[]): Snapshot {
  return {
    format: "mirante.municipios/v2",
    edition: data.edition,
    criteria: c,
    ids: rows.map((r) => r.id).sort(),
    values: Object.fromEntries(
      rows.map(({ id, population, previous, units, general, specialized, basic }) => [
        id,
        { population, previous, units, general, specialized, basic },
      ]),
    ),
  };
}
export async function readSnapshot(file: File, states: Record<string, string>): Promise<Snapshot> {
  if (file.size > 512000) throw new Error("O arquivo excede o limite de 512 KB.");
  const data = JSON.parse(await file.text());
  const c = data?.criteria;
  if (
    (data?.format !== "mirante.municipios/v1" && data?.format !== "mirante.municipios/v2") ||
    !c ||
    typeof c.uf !== "string" ||
    !Object.hasOwn(states, c.uf) ||
    typeof c.regiao !== "string" ||
    !/^([0-9]{6})?$/.test(c.regiao) ||
    !Number.isSafeInteger(c.min) ||
    c.min < 0 ||
    c.min > 250000000 ||
    typeof c.medida !== "string" ||
    !Object.hasOwn(measures, c.medida) ||
    typeof c.regra !== "string" ||
    !Object.hasOwn(rules, c.regra) ||
    typeof data.edition !== "string" ||
    data.edition.length > 180 ||
    !Array.isArray(data.ids) ||
    data.ids.length > 5571 ||
    new Set(data.ids).size !== data.ids.length ||
    data.ids.some((id: unknown) => typeof id !== "string" || !/^\d{7}$/.test(id))
  )
    throw new Error("Recorte municipal inválido.");
  const common = {
    edition: data.edition,
    criteria: { uf: c.uf, regiao: c.regiao, medida: c.medida, regra: c.regra, min: c.min },
    ids: data.ids,
  };
  if (data.format === "mirante.municipios/v1") return { ...common, format: data.format };
  if (!validValues(data.values, data.ids)) throw new Error("Valores municipais inválidos.");
  return { ...common, format: data.format, values: data.values };
}
export const route = "/atlas/municipios";
