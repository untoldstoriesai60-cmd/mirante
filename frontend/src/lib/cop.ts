import { api } from "./api";
import { getToken } from "./auth";

export type TrackKind = "aeronave" | "embarcacao" | "unidade" | "veiculo" | "sensor" | "satelite";

export interface Track {
  id: string;
  kind: TrackKind;
  label: string;
  source: string;
  entity_id: string | null;
  static: Record<string, unknown>;
  live: Record<string, unknown>;
  markings: string[];
  simulated: boolean;
  t: string | null;
  lat: number;
  lon: number;
  alt: number | null;
  speed: number | null;
  heading: number | null;
  trail?: [number, number][];
  age_s?: number;
}

export interface Satellite {
  id: string;
  norad: number;
  label: string;
  operador?: string;
  sensor?: string;
  tipo?: string;
  faixa_km?: number;
  lat: number;
  lon: number;
  alt_km: number;
  vel_kms: number;
  orbita: [number, number, number][];
  cobertura: GeoJSON.Polygon | null;
  idade_elementos_dias: number;
  aviso: string;
}

export interface Area {
  revision: string;
  project_id: number | null;
  id: number;
  name: string;
  kind: "aoi" | "geocerca" | "exclusao" | "referencia";
  geometry: GeoJSON.Polygon | GeoJSON.MultiPolygon;
  bbox: [number, number, number, number];
  rules: Record<string, unknown>;
  markings: string[];
  area_km2: number;
  created_by: string;
}

export interface Alert {
  id: number;
  kind: string;
  severity: "alta" | "media" | "baixa";
  title: string;
  body: string;
  track_ids: string[];
  aoi_id: number | null;
  lat: number | null;
  lon: number | null;
  at: string;
  status: "novo" | "em_analise" | "resolvido" | "descartado";
  assignee: string | null;
  markings: string[];
  history: { em: string; por: string; acao: string; nota?: string }[];
  simulated: boolean;
  version: number;
}

export interface Waypoint { lat: number; lon: number; nome: string; permanencia_min: number }

export interface RouteAnalysis {
  distancia_km: number;
  duracao_h: number;
  partida: string;
  chegada: string;
  pernas: { de: string; para: string; distancia_km: number; rumo: number; horas: number; chegada: string }[];
  geometria: GeoJSON.LineString;
  corredor: GeoJSON.Polygon;
  areas: { id: number; name: string; kind: string; severidade: string }[];
  ameacas: { id: string; kind: string; title: string; distancia_km: number; lat: number; lon: number; at: string }[];
  ameacas_por_tipo: Record<string, number>;
  trafego: { id: string; label: string; kind: string }[];
  alertas_abertos: { id: number; title: string }[];
  observacao: string;
}

export interface Route {
  id: number;
  name: string;
  mode: "aereo" | "maritimo" | "fluvial" | "terrestre";
  waypoints: Waypoint[];
  speed_kmh: number;
  departure: string | null;
  buffer_km: number;
  status: "rascunho" | "em_revisao" | "aprovada" | "executando" | "suspensa" | "concluida";
  markings: string[];
  analysis: RouteAnalysis;
  history: { em: string; por: string; acao: string; nota?: string }[];
  created_by: string;
  reviewed_by: string | null;
  version: number;
}

export interface CopState {
  agora: string;
  trilhas_ultima_hora: Record<string, number>;
  satelites: number;
  alertas_abertos: number;
  fontes: Record<string, { name: string; status: string | null; ultima: null | { status: string; em: string; mensagem: string; stats: Record<string, unknown> } }>;
  exercicio: { ativo: boolean; inicio: string | null };
}

export interface Imagery { key: string; label: string; url: string; max_zoom: number; atribuicao: string }

export interface Pass {
  inicio: string; fim: string; melhor_momento: string; distancia_nadir_km: number; altitude_km: number;
  elevacao_sol: number; imagem_util: boolean; observacao: string;
}

export type ObsQuestion = "desmatamento" | "fogo" | "alagamento" | "embarcacoes" | "mudanca";
export type SensorKind = "optico" | "radar" | "termico";

export interface Opportunity {
  satelite: string; norad: number; operador?: string; sensor?: string; capacidades: SensorKind[];
  resolucao_m?: number; inicio: string; fim: string; melhor_momento: string; distancia_nadir_km: number;
  elevacao_sol: number; util: boolean; motivo: string;
}

export interface ObsPlan {
  pergunta: ObsQuestion; rotulo: string; dica: string;
  area: { id: number; name: string; raio_km: number; lat: number; lon: number };
  janela: { inicio: string; fim: string; horas: number };
  satelites_considerados: number; oportunidades: Opportunity[]; uteis: number;
  primeira_util: Partial<Record<SensorKind, Opportunity | null>>;
  revisita_media_h: number | null;
  evidencias: { periodo_dias: number; eventos: Record<string, number>; ultimo_evento: { id: string; title: string; at: string } | null;
    trilhas?: { tipo: string; total: number; simuladas: number } };
  catalogos: { nome: string; url: string }[]; aviso: string; limite: string;
}

export interface Scene {
  id: string; colecao: string | null; satelite: string; sensor?: string; tipo?: string; resolucao_m?: number | null;
  data: string; nuvens: number | null; util: boolean; miniatura: string | null; link: string | null; fonte: string;
  cobertura?: number | null; recorte?: Area["geometry"] | null; tem_scl?: boolean;
  scl?: { rgb?: { png: string; sha256: string }; rgb_error?: string; previa_png: string; pixels: number; pixels_nuvens: number; nuvens: number; sombra: number; dados_pct: number; sha256: string } | null;
  triagem?: "revisar" | "incerta" | "nuvens" | "parcial"; motivo?: string;
  consultada_em?: string; nota?: string; registrada_em?: string; por?: string;
}

export interface SceneOverlay {
  geometry: Area["geometry"];
  bbox: Area["bbox"];
  scene: Scene;
  dismiss: () => void;
}

export interface ObsRequest {
  id: number; area_id: number; area: string | null; pergunta: ObsQuestion; rotulo: string; prioridade: "rotina" | "urgente";
  horas: number; nuvens_max: number; cobertura_min: number; status: "planejado" | "atendido" | "encerrado" | "cancelado"; nota: string;
  plano: ObsPlan; entregas: Scene[]; markings: string[]; history: { em: string; por: string; acao: string; nota?: string }[];
  created_by: string; created_at: string; checked_at: string | null; updated_at: string; version: number;
}

export const OBS_STATUS: Record<ObsRequest["status"], string> = {
  planejado: "Planejado", atendido: "Atendido", encerrado: "Encerrado", cancelado: "Cancelado",
};
export const SENSOR_LABEL: Record<SensorKind, string> = { optico: "Óptico", radar: "Radar", termico: "Térmico" };

export const KIND_LABEL: Record<string, string> = {
  aeronave: "Aeronaves", embarcacao: "Embarcações", unidade: "Unidades", veiculo: "Veículos", sensor: "Sensores",
  satelite: "Satélites",
};

export const ALERT_LABEL: Record<string, string> = {
  squawk: "Transponder", geocerca_entrada: "Entrada em área", geocerca_saida: "Saída de área", lacuna_ais: "Lacuna AIS",
  permanencia: "Permanência", encontro: "Encontro no mar", ambiental: "Ambiental",
};

export const ROUTE_STATUS: Record<Route["status"], string> = {
  rascunho: "Rascunho", em_revisao: "Em revisão", aprovada: "Aprovada", executando: "Em execução",
  suspensa: "Suspensa", concluida: "Concluída",
};

export const NEXT_STATUS: Record<Route["status"], Route["status"][]> = {
  rascunho: ["em_revisao"], em_revisao: ["aprovada", "rascunho"], aprovada: ["executando", "rascunho"],
  executando: ["concluida", "suspensa"], suspensa: ["executando", "concluida"], concluida: [],
};

export const cop = {
  state: () => api.get<CopState>("/cop/estado"),
  layers: () => api.get<{ imagens: Imagery[]; data_imagens: string }>("/cop/camadas"),
  tracks: (params: Record<string, string | number | boolean | undefined> = {}) => api.get<Track[]>("/cop/trilhas", params),
  instant: (t: string, trail = 20) => api.get<Track[]>("/cop/instante", { t, rastro_min: trail }),
  history: (id: string, inicio?: string, fim?: string) =>
    api.get<{ track: Track; points: { t: string; lat: number; lon: number; alt: number | null }[] }>(
      `/cop/trilhas/${encodeURIComponent(id)}/historico`, { inicio, fim }),
  satellites: (t?: string, orbit = 95) => api.get<{ t: string; satelites: Satellite[] }>("/cop/satelites", { t, orbita_min: orbit }),
  passes: (norad: number, params: { lat?: number; lon?: number; area?: number; horas?: number }) =>
    api.get<{ satelite: string; passagens: Pass[] }>(`/cop/satelites/${norad}/passagens`, params),
  events: (tipos: string, dias: number) => api.get<GeoJSON.FeatureCollection>("/cop/eventos", { tipos, dias }),
  areas: (tipos?: string) => api.get<Area[]>("/cop/areas", { tipos }),
  saveArea: (body: Partial<Area>) => api.post<Area>("/cop/areas", body),
  deleteArea: (id: number) => api.del<void>(`/cop/areas/${id}`).catch(() => undefined),
  areaContent: (id: number) => api.get<{
    area: { name: string; area_km2: number }; eventos_por_tipo: Record<string, number>;
    entidades: { id: string; name: string; type: string }[]; trilhas: Track[];
  }>(`/cop/areas/${id}/conteudo`),
  alerts: (status = "novo,em_analise") => api.get<Alert[]>("/cop/alertas", { status }),
  updateAlert: (id: number, body: { status: Alert["status"]; version: number; note?: string }) =>
    api.post<Alert>(`/cop/alertas/${id}`, body),
  search: (q: string) => api.get<{ trilhas: Track[]; areas: { id: number; name: string; kind: string; bbox: number[] }[] }>(
    "/cop/busca", { q }),
  routes: () => api.get<Route[]>("/cop/rotas"),
  saveRoute: (body: unknown, id?: number) => id ? api.put<Route>(`/cop/rotas/${id}`, body) : api.post<Route>("/cop/rotas", body),
  transition: (id: number, body: { status: Route["status"]; version: number; note: string }) =>
    api.post<Route>(`/cop/rotas/${id}/transicao`, body),
  routePosition: (id: number, t?: string) =>
    api.get<{ lat?: number; lon?: number; fase?: string }>(`/cop/rotas/${id}/posicao`, { t }),
  analyze: () => api.post<Record<string, number>>("/cop/analisar"),
  startExercise: () => api.post<Record<string, unknown>>("/cop/exercicio?minutos=30"),
  stopExercise: () => api.del<Record<string, number>>("/cop/exercicio"),
  questions: () => api.get<Record<ObsQuestion, { rotulo: string; sensores: SensorKind[]; dica: string }>>("/cop/observacao/perguntas"),
  plan: (body: { area_id: number; pergunta: ObsQuestion; horas: number }) => api.post<ObsPlan>("/cop/observacao/planejar", body),
  scenes: (area_id: number, pergunta: ObsQuestion, dias = 15, nuvens_max = 60, cobertura_min = 90, ate?: string) =>
    api.get<{ cenas: Scene[]; encontradas: number; parcial: boolean }>("/cop/observacao/cenas",
      { area_id, pergunta, dias, nuvens_max, cobertura_min, ate }),
  measureScene: (area_id: number, item_id: string, cobertura_min: number, nuvens_max: number, com_cor = false, revisao?: string) =>
    api.post<Scene>("/cop/observacao/medir", { area_id, item_id, cobertura_min, nuvens_max, com_cor, revisao }),
  measureDelivery: (id: number, item_id: string) =>
    api.post<ObsRequest>(`/cop/pedidos/${id}/medir`, { item_id }),
  requests: (status?: string) => api.get<ObsRequest[]>("/cop/pedidos", { status }),
  request: (id: number) => api.get<ObsRequest>(`/cop/pedidos/${id}`),
  createRequest: (body: { area_id: number; pergunta: ObsQuestion; horas: number; prioridade: string; nuvens_max: number; cobertura_min: number; nota: string }) =>
    api.post<ObsRequest>("/cop/pedidos", body),
  replan: (id: number) => api.post<ObsRequest>(`/cop/pedidos/${id}/replanejar`),
  checkRequest: (id: number) => api.post<{ novas: number; encontradas: number; parcial: boolean; pedido: ObsRequest }>(`/cop/pedidos/${id}/conferir`),
  deliver: (id: number, body: Record<string, unknown>) => api.post<ObsRequest>(`/cop/pedidos/${id}/entregas`, body),
  requestTransition: (id: number, body: { status: ObsRequest["status"]; version: number; note: string }) =>
    api.post<ObsRequest>(`/cop/pedidos/${id}/transicao`, body),
  collect: (connector: string, params: Record<string, string> = {}) =>
    api.post<{ id: number; status: string }>(`/connectors/${connector}/run`, { params }),
};

/** Fluxo ao vivo por fetch (aceita o cabeçalho de autorização, ao contrário do EventSource). */
export async function liveStream(onUpdate: (data: { t: string; tracks: Track[]; alerts: Alert[] }) => void,
  signal: AbortSignal): Promise<void> {
  const token = await getToken();
  const r = await fetch("/api/cop/fluxo", { headers: token ? { Authorization: `Bearer ${token}` } : {}, signal });
  if (!r.ok || !r.body) throw new Error(`Fluxo ao vivo indisponível (${r.status})`);
  const reader = r.body.getReader();
  const dec = new TextDecoder();
  let buf = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) return;
    buf += dec.decode(value, { stream: true });
    let idx;
    while ((idx = buf.indexOf("\n\n")) >= 0) {
      const block = buf.slice(0, idx);
      buf = buf.slice(idx + 2);
      const data = block.split("\n").filter((l) => l.startsWith("data: ")).map((l) => l.slice(6)).join("");
      if (data) onUpdate(JSON.parse(data));
    }
  }
}

// --------------------------------------------------------------------------- camadas e utilidades da tela
export type LayerKey = "aeronave" | "embarcacao" | "unidade" | "rastros" | "satelites" | "orbitas" | "coberturas" |
  "fire" | "deter" | "earthquake" | "natural" | "areas" | "ti" | "uc" | "rotas" | "ufs";

export const LAYERS: { key: LayerKey; label: string; color: string; group: string }[] = [
  { key: "aeronave", label: "Aeronaves", color: "#38bdf8", group: "Trilhas" },
  { key: "embarcacao", label: "Embarcações", color: "#34d399", group: "Trilhas" },
  { key: "unidade", label: "Unidades, veículos e sensores", color: "#fbbf24", group: "Trilhas" },
  { key: "rastros", label: "Rastros", color: "#94a3b8", group: "Trilhas" },
  { key: "satelites", label: "Satélites", color: "#facc15", group: "Espaço" },
  { key: "orbitas", label: "Traço da órbita", color: "#fde68a", group: "Espaço" },
  { key: "coberturas", label: "Faixa imageada ou horizonte", color: "#fef08a", group: "Espaço" },
  { key: "fire", label: "Focos de calor (INPE)", color: "#ef4444", group: "Eventos" },
  { key: "deter", label: "Alertas de desmatamento (DETER)", color: "#f97316", group: "Eventos" },
  { key: "earthquake", label: "Sismos", color: "#c084fc", group: "Eventos" },
  { key: "natural", label: "Eventos naturais", color: "#22d3ee", group: "Eventos" },
  { key: "areas", label: "Áreas, geocercas e exclusões", color: "#60a5fa", group: "Áreas" },
  { key: "ti", label: "Terras indígenas", color: "#fb923c", group: "Áreas" },
  { key: "uc", label: "Unidades de conservação", color: "#4ade80", group: "Áreas" },
  { key: "rotas", label: "Rotas planejadas", color: "#e2e8f0", group: "Áreas" },
  { key: "ufs", label: "Divisas estaduais", color: "#64748b", group: "Áreas" },
];

export const LAYER_COLOR = Object.fromEntries(LAYERS.map((l) => [l.key, l.color])) as Record<LayerKey, string>;

export const DEFAULT_LAYERS: Record<LayerKey, boolean> = {
  aeronave: true, embarcacao: true, unidade: true, rastros: true, satelites: true, orbitas: true, coberturas: false,
  fire: false, deter: true, earthquake: false, natural: false, areas: true, ti: true, uc: false, rotas: true, ufs: true,
};

export const AREA_KIND: Record<Area["kind"], string> = {
  aoi: "Área de interesse", geocerca: "Geocerca", exclusao: "Área de exclusão", referencia: "Referência oficial",
};

export const MODE_LABEL: Record<Route["mode"], string> = {
  aereo: "Aéreo", maritimo: "Marítimo", fluvial: "Fluvial", terrestre: "Terrestre",
};

export const EVENT_LABEL: Record<string, string> = {
  fire: "Foco de calor", deter: "Alerta DETER", earthquake: "Sismo", natural: "Evento natural",
};

export type Selection = { kind: "track" | "sat" | "area" | "event" | "alert" | "route" | "pedido"; id: string } | null;
export type Draft = { tool: "area" | "route"; points: [number, number][] } | null;

export function layerOf(kind: string): LayerKey {
  return kind === "aeronave" || kind === "embarcacao" ? kind : "unidade";
}

export function areaLayer(a: Area): LayerKey {
  if (a.kind !== "referencia") return "areas";
  return a.rules.camada === "unidades_conservacao" ? "uc" : "ti";
}

const R = 6371.0088;
const rad = (d: number) => (d * Math.PI) / 180;

/** Distância em km entre dois pontos [lon, lat]. */
export function haversine(a: [number, number], b: [number, number]): number {
  const dLat = rad(b[1] - a[1]);
  const dLon = rad(b[0] - a[0]);
  const h = Math.sin(dLat / 2) ** 2 + Math.cos(rad(a[1])) * Math.cos(rad(b[1])) * Math.sin(dLon / 2) ** 2;
  return 2 * R * Math.asin(Math.min(1, Math.sqrt(h)));
}

/** Rumo inicial em graus (0 = norte) de a para b, ambos [lon, lat]. */
export function bearing(a: [number, number], b: [number, number]): number {
  const y = Math.sin(rad(b[0] - a[0])) * Math.cos(rad(b[1]));
  const x = Math.cos(rad(a[1])) * Math.sin(rad(b[1])) - Math.sin(rad(a[1])) * Math.cos(rad(b[1])) * Math.cos(rad(b[0] - a[0]));
  return ((Math.atan2(y, x) * 180) / Math.PI + 360) % 360;
}

export function pathKm(points: [number, number][]): number {
  let total = 0;
  for (let i = 1; i < points.length; i++) total += haversine(points[i - 1], points[i]);
  return total;
}

export function sceneTime(value: string) {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "Data indisponível"
    : date.toLocaleString("pt-BR", { dateStyle: "short", timeStyle: "short" });
}

const TIME = new Intl.DateTimeFormat("pt-BR", { hour: "2-digit", minute: "2-digit", second: "2-digit" });
const DATE_TIME = new Intl.DateTimeFormat("pt-BR", {
  day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit",
});

export function fmtTime(value: string | number | null | undefined, withDate = true): string {
  if (value == null) return "—";
  const d = new Date(value);
  return Number.isNaN(d.getTime()) ? "—" : (withDate ? DATE_TIME : TIME).format(d);
}

export function fmtAgo(value: string | null | undefined, ref = Date.now()): string {
  if (!value) return "";
  const s = Math.round((ref - Date.parse(value)) / 1000);
  if (s < 0) return "no futuro";
  if (s < 90) return `há ${s} s`;
  if (s < 5400) return `há ${Math.round(s / 60)} min`;
  if (s < 172800) return `há ${Math.round(s / 3600)} h`;
  return `há ${Math.round(s / 86400)} dias`;
}

export function fmtCoord(lat: number, lon: number): string {
  const ns = lat < 0 ? "S" : "N";
  const ew = lon < 0 ? "O" : "L";
  return `${Math.abs(lat).toFixed(4)}° ${ns}  ${Math.abs(lon).toFixed(4)}° ${ew}`;
}

export function trackLabel(t: { label: string; simulated: boolean }): string {
  return t.simulated && !t.label.startsWith("[EXERCÍCIO]") ? `[EXERCÍCIO] ${t.label}` : t.label;
}
