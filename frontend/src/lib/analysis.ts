import { api } from "./api";
import { getToken } from "./auth";

// --------------------------------------------------------------------------- explorador de objetos
export type Filter =
  | { op: "em" | "nao_em"; campo: string; valores: string[] }
  | { op: "entre"; campo: string; min?: number | string | null; max?: number | string | null; max_inclusivo?: boolean }
  | { op: "contem"; campo: string; valor: string }
  | { op: "vazio" | "nao_vazio"; campo: string }
  | { op: "texto"; valor: string; negar?: boolean; exato?: boolean }
  | { op: "caixa"; campo: "geo"; min_lat: number; max_lat: number; min_lon: number; max_lon: number }
  | { op: "vinculo"; tipo_relacao?: string; direcao?: "saida" | "entrada" | "qualquer"; negar?: boolean;
      alvo?: { tipo: string; filtros: Filter[] } | { ids: string[] }; rotulo?: string }
  | { op: "lista"; id: number; rotulo?: string }
  | { op: "ou"; filtros: Filter[] };

export interface ChartSpec { campo: string; agregacao?: { op: "soma" | "media" | "max" | "min"; campo: string } }

export interface ChartResult {
  campo: string; tipo?: "lista" | "histograma" | "datas" | "mapa"; erro?: string; total?: number; protegidos?: number;
  sem_valor?: number; distintos?: number; outros?: number;
  valores?: { valor: string; n: number; agregado?: number | null }[];
  agregacao?: { op: string; campo: string };
  faixas?: { inicio: number | string; fim: number | string; n: number; rotulo?: string; ultima?: boolean; aberta?: boolean }[];
  estatisticas?: { min: number; max: number; soma: number; media: number; n: number };
  unidade?: string;
  grupos?: { lat: number; lon: number; n: number; min_lat: number; max_lat: number; min_lon: number; max_lon: number }[];
  limites?: { min_lat: number; max_lat: number; min_lon: number; max_lon: number };
}

export interface PropertyInfo { campo: string; rotulo: string; tipo: string; acesso: "livre" | "protegida" }

export interface ExploreItem {
  id: string; name: string; type: string; lat: number | null; lon: number | null; source: string;
  properties: Record<string, unknown>; markings: string[]; redacted?: boolean;
}

export interface LinkSummary {
  tipo_relacao: string; direcao: "saida" | "entrada"; tipo: string; tipo_rotulo: string; objetos: number; de: number;
}

export interface ExploreResult {
  tipo: string; tipo_rotulo: string; total: number; total_do_tipo: number; truncado: boolean; protegidos: number;
  protegidos_fora_do_filtro: number; graficos: ChartResult[]; itens: ExploreItem[]; vinculos: LinkSummary[];
  propriedades: PropertyInfo[];
}

export interface ExploreType {
  key: string; label: string; description: string; color: string; icon: string; objetos: number; propriedades: number;
  vinculos: { tipo_relacao: string; direcao: string; tipo: string }[];
}

export interface SavedItem {
  id: number; tipo_salvo: "exploracao" | "comparacao" | "lista"; nome: string; descricao: string; dono: string;
  compartilhado: boolean; tipo: string; spec: { filtros?: Filter[]; graficos?: ChartSpec[]; comparacao?: Filter[] };
  objetos: number; criado_em: string | null; atualizado_em: string | null; ids?: string[]; ocultos?: number;
}

export interface QueryBody {
  tipo: string; filtros: Filter[]; graficos?: ChartSpec[] | null; ordenar?: string; limite?: number;
  deslocamento?: number; vinculos?: boolean;
}

export const explorer = {
  types: () => api.get<ExploreType[]>("/explorador/tipos"),
  query: (body: QueryBody) => api.post<ExploreResult>("/explorador/consulta", body),
  saved: (tipo_salvo?: string) => api.get<SavedItem[]>("/explorador/salvos", { tipo_salvo }),
  getSaved: (id: number) => api.get<SavedItem>(`/explorador/salvos/${id}`),
  save: (body: Partial<SavedItem> & { tipo: string; nome: string; ids?: string[] }) =>
    api.post<SavedItem>("/explorador/salvos", body),
  remove: (id: number) => api.del<void>(`/explorador/salvos/${id}`),
  /** Baixa o CSV do conjunto filtrado. */
  exportCsv: async (body: QueryBody) => {
    const token = await getToken();
    const r = await fetch("/api/explorador/exportar", {
      method: "POST", body: JSON.stringify(body),
      headers: { "Content-Type": "application/json", ...(token ? { Authorization: `Bearer ${token}` } : {}) },
    });
    if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail ?? r.statusText);
    const url = URL.createObjectURL(await r.blob());
    const a = document.createElement("a");
    a.href = url;
    a.download = `${body.tipo}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  },
};

// --------------------------------------------------------------------------- mineração de processos
export interface ProcessState {
  key: string; label: string; sla_horas: number | null; inicial: boolean; final: boolean; descricao?: string;
}

export interface ProcessModel {
  key: string; nome: string; descricao: string; tipo: string | null; propriedade_estado: string | null;
  estados: ProcessState[]; transicoes: { de: string; para: string; rotulo: string }[]; excluidos: string[];
  simulado: boolean; criado_por: string; eventos: number; casos: number; origens: Record<string, number>;
}

export type ElementStatus = "existente" | "minerado" | "sem_dados";

export interface DurationStats { n: number; mediana: number; media: number; p90: number; max: number }

export interface ProcessNode {
  key: string; label: string; status: ElementStatus; inicial: boolean; final: boolean; sla_horas: number | null;
  visitas: number; casos: number; atuais: number; duracao: DurationStats | null; duracao_atual: DurationStats | null;
  sla_violados_hist: number; sla_violados_agora: number; coluna: number; linha: number;
}

export interface ProcessEdge {
  de: string; para: string; status: ElementStatus; n: number; casos: number; ultima: number;
  mediana_horas: number | null; rotulo: string;
}

export interface ProcessAnalysis {
  processo: string; modo: "definicao" | "mineracao"; percentual: number;
  resumo: {
    casos: number; casos_no_registro: number; desvios: number; desvios_incluidos: boolean; concluidos: number;
    abertos: number; ciclo_mediano_dias: number | null; sla_violados_agora: number;
    transicoes_mineradas_ocultas: number; ocultos_por_marcacao: number; protegidos: number; eventos: number;
  };
  estados: ProcessNode[]; transicoes: ProcessEdge[];
  caminhos: { estados: string[]; n: number; pct: number; conforme: boolean; concluido: boolean; mediana_dias: number }[];
  duracoes: { faixas: { inicio: number; fim: number; concluidos: number; abertos: number }[]; unidade: string };
  alertas_sla: { caso: string; estado: string; horas: number; sla_horas: number }[];
  excluidos: string[];
}

export interface CaseSelection {
  estado?: string; transicao?: [string, string]; modo?: "atual" | "historico" | "qualquer" | "ultima";
  caminho?: string[]; duracao?: [number, number]; sla?: boolean;
}

export interface ProcessCase {
  caso: string; nome: string; objeto: boolean; estado: string; estado_rotulo: string; desde: string;
  horas_no_estado: number | null; ciclo_dias: number; passos: number; conforme: boolean; concluido: boolean;
  sla_violado: boolean;
}

export interface CaseTimeline {
  caso: string; nome: string;
  eventos: { estado: string; rotulo: string; em: string; ator: string; acao: string; origem: string; horas: number;
    em_andamento: boolean; sla_horas: number | null; sla_violado: boolean; definido: boolean }[];
}

export interface AnalysisParams { modo: "definicao" | "mineracao"; percentual: number; incluir_desvios: boolean }

export const processes = {
  list: () => api.get<ProcessModel[]>("/processos"),
  create: (body: { key: string; nome: string; descricao?: string; estados?: ProcessState[] }) =>
    api.post<ProcessModel>("/processos", body),
  analyze: (key: string, params: AnalysisParams) => api.post<ProcessAnalysis>(`/processos/${key}/analise`, params),
  cases: (key: string, params: AnalysisParams & { selecao: CaseSelection; limite?: number }) =>
    api.post<{ total: number; casos: ProcessCase[]; objetos: number; ids_objetos: string[]; tipo: string | null }>(
      `/processos/${key}/casos`, params),
  timeline: (key: string, caso: string) => api.get<CaseTimeline>(`/processos/${key}/casos/${encodeURIComponent(caso)}`),
  importCsv: (key: string, conteudo: string) =>
    api.post<{ importados: number; ignorados: number; casos: number; erros: { linha: number; erro: string }[] }>(
      `/processos/${key}/importar`, { conteudo }),
  accept: (key: string, estados: string[], transicoes: [string, string][]) =>
    api.post<ProcessModel>(`/processos/${key}/aceitar`, { estados, transicoes }),
  exclude: (key: string, elementos: string[], excluir = true) =>
    api.post<ProcessModel>(`/processos/${key}/excluir`, { elementos, excluir }),
  demo: () => api.post<{ criado: boolean; processo: ProcessModel }>("/processos/demo/contratacoes"),
  resetDemo: () => api.del<{ removidos: number }>("/processos/demo/contratacoes"),
};

export const fmtHours = (h: number | null | undefined) => {
  if (h === null || h === undefined) return "—";
  if (h < 48) return `${h.toLocaleString("pt-BR", { maximumFractionDigits: 1 })} h`;
  return `${(h / 24).toLocaleString("pt-BR", { maximumFractionDigits: 1 })} d`;
};
