/** Dados públicos consultados pelo navegador. Nunca encaminhar o token da instalação. */
export const minute = 60_000;
export const ports = {
  "9755371": "San Juan · Porto Rico",
  "8723214": "Virginia Key · Flórida",
  "8724580": "Key West · Flórida",
};
export const cities = {
  SBKP: "Campinas · SP",
  SBFL: "Florianópolis · SC",
  SBVT: "Vitória · ES",
};
export const buoyUrl = "https://api-boias.remobs.com.br/public/moored/stations";
export const weatherUrl = (id: string) => "https://mesonet.agron.iastate.edu/json/current.py?network=BR__ASOS&station=" + id;
export function levelUrl(id: string, forecast = false) {
  const product = forecast ? "predictions" : "water_level";
  return `https://api.tidesandcurrents.noaa.gov/api/prod/datagetter?station=${id}&product=${product}` +
    "&datum=MLLW&time_zone=gmt&units=metric&format=json&range=24&application=Mirante" + (forecast ? "&interval=6" : "");
}

export interface Buoy {
  id: number;
  name: string;
  place: string;
  project: string;
  time: number | null;
}
export interface Reading {
  time: number;
  value: number;
  quality: string;
  flags: string;
}
export interface Weather {
  time: number;
  temperature: number | null;
  wind: number | null;
  dew: number | null;
}

type Obj = Record<string, unknown>;
const isObj = (v: unknown): v is Obj => !!v && typeof v === "object" && !Array.isArray(v);
const numeric = (v: unknown) => (typeof v === "number" || (typeof v === "string" && /^-?\d+(\.\d+)?$/.test(v)))
  && Number.isFinite(Number(v)) ? Number(v) : null;

function validTime(v: unknown, now: number): number | null {
  if (typeof v !== "string" || !/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?(Z|[+-]\d\d:\d\d)$/.test(v)) return null;
  const time = Date.parse(v);
  return Number.isFinite(time) && time <= now ? time : null;
}

export function readBuoys(body: unknown, now: number): Buoy[] {
  if (!Array.isArray(body)) throw Error("Catálogo de boias inválido.");
  const result = new Map<number, Buoy>();
  for (const row of body) {
    if (!isObj(row) || row.mode !== "FUNDEADA" || typeof row.id !== "number" || !Number.isInteger(row.id)
      || typeof row.name !== "string" || typeof row.local !== "string" || typeof row.project !== "string") continue;
    const time = validTime(row.last_date_time, now);
    if (result.has(row.id) && (result.get(row.id)?.time ?? 0) >= (time ?? 0)) continue;
    result.set(row.id, { id: row.id, name: row.name, place: row.local, project: row.project, time });
  }
  if (!result.size) throw Error("Nenhuma boia fundeada na resposta.");
  return [...result.values()].sort((a, b) => a.place.localeCompare(b.place, "pt-BR") || a.id - b.id);
}

export function readWeather(body: unknown, id: string, now: number): Weather {
  if (!isObj(body) || body.id !== id || body.network !== "BR__ASOS" || !isObj(body.last_ob)) {
    throw Error("Estação meteorológica não confirmada.");
  }
  const row = body.last_ob;
  const time = validTime(row.utc_valid, now);
  if (!time) throw Error("Horário meteorológico ausente, inválido ou futuro.");
  const celsius = (v: number | null) => v === null ? null : (v - 32) / 1.8;
  const temperature = celsius(numeric(row["airtemp[F]"]));
  const dew = celsius(numeric(row["dewpointtemp[F]"]));
  const kt = numeric(row["windspeed[kt]"]);
  const wind = kt === null || kt < 0 ? null : kt * 1.852;
  if (temperature === null && wind === null && dew === null) throw Error("Sem medições meteorológicas válidas.");
  return { time, temperature, wind, dew };
}

// A NOAA devolve datas sem fuso. Os dois produtos foram solicitados em GMT e referidos ao MLLW.
export function readLevels(body: unknown, id: string, now: number, forecast = false): Reading[] {
  const items = isObj(body) && body[forecast ? "predictions" : "data"];
  if (!Array.isArray(items) || (!forecast && (!isObj(body) || !isObj(body.metadata) || body.metadata.id !== id))) {
    throw Error("Série marítima não confirmada.");
  }
  const readings = new Map<number, Reading>();
  for (const row of items) {
    if (!isObj(row) || typeof row.t !== "string" || !/^\d{4}-\d\d-\d\d \d\d:\d\d$/.test(row.t)) continue;
    const iso = row.t.replace(" ", "T") + ":00Z";
    const time = validTime(iso, now);
    const value = numeric(row.v);
    if (!time || new Date(time).toISOString().slice(0, 16) !== iso.slice(0, 16) || value === null) continue;
    const quality = forecast ? "Prevista" : row.q === "p" ? "Preliminar" : row.q === "v" ? "Verificada" : "Sem classificação";
    const flags = typeof row.f === "string" ? row.f : "";
    readings.set(time, { time, value, quality, flags });
  }
  if (!readings.size) throw Error("Sem valores válidos na série.");
  return [...readings.values()].sort((a, b) => a.time - b.time);
}

export function compareLevels(observations: Reading[], predictions: Reading[]) {
  const predicted = new Map(predictions.map(r => [r.time, r.value]));
  return observations.map(r => {
    const expected = predicted.get(r.time);
    return { ...r, expected, difference: expected === undefined ? undefined : (r.value - expected) * 100 };
  });
}

export const ageMinutes = (time: number, now: number) => Math.max(0, Math.floor((now - time) / minute));
export function age(time: number | null, now: number) {
  if (time === null) return "Sem horário";
  const n = ageMinutes(time, now);
  if (n < 1) return "< 1 min";
  if (n < 60) return n + " min";
  if (n < 1440) return Math.floor(n / 60) + " h " + n % 60 + " min";
  return Math.floor(n / 1440) + " d " + Math.floor(n % 1440 / 60) + " h";
}

export function csv(rows: (string | number | undefined)[][]) {
  const quote = (v: string | number | undefined) => {
    let s = typeof v === "number" ? String(v).replace(".", ",") : v ?? "";
    if (typeof v === "string" && /^[\s]*[=+@-]/.test(s)) s = "'" + s;
    return '"' + s.replaceAll('"', '""') + '"';
  };
  return "\uFEFF" + rows.map(row => row.map(quote).join(";")).join("\r\n");
}
