import { api, ApiError } from "./api";
import { getToken } from "./auth";

// --------------------------------------------------------------------------- IA governada
export interface AIStep {
  tool?: string; args?: unknown; result_preview?: string; lidos?: string[]; protegidos?: string[];
}

export interface AIRun {
  id: number; at: string | null; node: string; username: string; kind: string; agent: string; model: string;
  task: string; status: string; error: string | null; duration_ms: number | null; tools: (string | undefined)[];
  read: number; markings: string[]; redacted: number; proposals: number[]; answer: string;
  steps?: AIStep[]; read_ids?: string[]; engine?: string;
}

export interface AIProposal {
  id: number; uid: string; node: string; created_at: string | null; run_id: number | null; agent: string;
  requested_by: string; action: string; action_label: string; parameters: Record<string, unknown>;
  justification: string; status: "pendente" | "aprovada" | "rejeitada" | "falhou" | "avaliacao";
  reviewed_by: string | null; reviewed_at: string | null; review_note: string | null;
  result: Record<string, unknown> | null;
}

export interface EvalCheck { tipo: string; ferramenta?: string; texto?: string; acao?: string }

export interface AIEval {
  id: number; name: string; description: string; agent: string; task: string; profile: string; profile_label: string;
  checks: EvalCheck[]; created_by: string | null; last_run_at: string | null; last_passed: boolean | null;
  last_result: {
    run_id?: number; answer?: string; executado_por?: string; perfil?: string;
    checks?: (EvalCheck & { rotulo: string; ok: boolean; detalhe: string })[];
  } | null;
}

export const aiGov = {
  runs: (params?: { tipo?: string; usuario?: string }) => api.get<AIRun[]>("/ia/execucoes", params),
  run: (id: number) => api.get<AIRun>(`/ia/execucoes/${id}`),
  proposals: (status?: string) => api.get<AIProposal[]>("/ia/propostas", { status }),
  approve: (id: number, nota = "") => api.post<AIProposal>(`/ia/propostas/${id}/aprovar`, { nota }),
  reject: (id: number, nota: string) => api.post<AIProposal>(`/ia/propostas/${id}/rejeitar`, { nota }),
  checkTypes: () => api.get<{ verificacoes: Record<string, string>; perfis: Record<string, string> }>("/ia/verificacoes"),
  evals: () => api.get<AIEval[]>("/ia/avaliacoes-de-agentes"),
  saveEval: (body: Omit<AIEval, "id" | "profile_label" | "created_by" | "last_run_at" | "last_passed" | "last_result">, id?: number) =>
    id ? api.put<AIEval>(`/ia/avaliacoes-de-agentes/${id}`, body) : api.post<AIEval>("/ia/avaliacoes-de-agentes", body),
  deleteEval: (id: number) => api.del(`/ia/avaliacoes-de-agentes/${id}`),
  runEval: (id: number) => api.post<AIEval>(`/ia/avaliacoes-de-agentes/${id}/executar`),
};

// --------------------------------------------------------------------------- borda e sincronização
export interface NodeInfo {
  id: string; nome: string; habilitacoes: string[]; escopo: Record<string, unknown>; criado_por: string | null;
  criado_em: string | null; visto_em: string | null; recebido_ate: number; revogado: boolean; tem_chave: boolean;
}

export interface SyncResult {
  modo: string; enviados: number; recebidos: number; aplicados: number; conflitos: number;
  conflitos_na_central: number; retidos_pela_central: number; recusados_pela_central?: number; bytes_recebidos: number;
  bytes_recebidos_comprimidos: number; em: string;
}

export interface EdgeState {
  ativo: boolean; papel: "central" | "borda" | string; no_id: string; no_nome: string; central_url: string;
  tem_token: boolean; conexao: boolean; banda_baixa: boolean; pendentes: number; enviado_ate: number;
  recebido_ate: number; recebido_meta_ate: number; ultima_sincronizacao: string | null;
  ultimo_resultado: SyncResult | null; conflitos_abertos: number; mudancas: number;
  chave_publica?: string; impressao?: string; bordas?: NodeInfo[];
}

export interface Conflict {
  id: number; em: string | null; tipo: string; objeto: string; campo: string; valor_local: unknown;
  valor_remoto: unknown; origem_remota: string; valor_anterior: unknown; tem_anterior: boolean;
  vencedor: "local" | "remoto" | string; status: string; resolvido_por: string | null; resolvido_em: string | null;
}

export interface ChangeRec {
  uid: string; origin: string; hlc: string; base_hlc?: string | null; kind: string; object_id: string; op: string;
  fields: Record<string, unknown>; markings: string[]; seq: number; em?: string | null;
}

export interface PackageInfo {
  id: string; direcao: "gerado" | "importado"; tipo: string; origem: string; destino: string; chave: string;
  versao: string; bytes: number; status: string; detalhe: Record<string, unknown> | null; por: string | null; em: string | null;
}

export interface TrustedKey { impressao: string; nome: string; adicionada_por: string | null; adicionada_em: string | null; revogada: boolean }

async function rawPost(path: string, body?: Blob | ArrayBuffer): Promise<Response> {
  const h: Record<string, string> = { "Content-Type": "application/octet-stream" };
  const t = await getToken();
  if (t) h.Authorization = `Bearer ${t}`;
  const r = await fetch(`/api${path}`, { method: "POST", headers: h, body: body ?? new ArrayBuffer(0) });
  if (!r.ok) {
    let msg = r.statusText;
    try {
      const j = await r.json();
      msg = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail ?? j);
    } catch { /* corpo não-JSON */ }
    throw new ApiError(r.status, msg);
  }
  return r;
}

function saveBlob(r: Response, blob: Blob) {
  const name = /filename="([^"]+)"/.exec(r.headers.get("Content-Disposition") ?? "")?.[1] ?? "pacote.mirpkg";
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
  return name;
}

export const edge = {
  state: () => api.get<EdgeState>("/borda/estado"),
  configure: (body: { papel: string; no_id: string; no_nome?: string; central_url?: string; token?: string; chave_central?: string; ativo?: boolean }) =>
    api.post<EdgeState>("/borda/configurar", body),
  link: (conexao: boolean, banda_baixa?: boolean) => api.post<EdgeState>("/borda/conexao", { conexao, banda_baixa }),
  sync: (modo?: string) => api.post<SyncResult>("/borda/sincronizar", { modo }),
  register: (body: { id: string; nome: string; habilitacoes: string[]; escopo: Record<string, unknown>; chave_publica: string }) =>
    api.post<NodeInfo & { token: string; chave_central: string; aviso: string }>("/borda/nos", body),
  revokeNode: (id: string) => api.post<NodeInfo>(`/borda/nos/${encodeURIComponent(id)}/revogar`),
  conflicts: (status = "aberto") => api.get<Conflict[]>("/borda/conflitos", { status }),
  resolve: (id: number, decisao: "manter" | "trocar" | "somar") => api.post<Conflict>(`/borda/conflitos/${id}/resolver`, { decisao }),
  changes: (limite = 50) => api.get<ChangeRec[]>("/borda/mudancas", { limite }),
  keys: () => api.get<{ esta_instalacao: { impressao: string; chave_publica: string }; confiaveis: TrustedKey[] }>("/borda/chaves"),
  trust: (nome: string, chave_publica: string) => api.post<TrustedKey>("/borda/chaves", { nome, chave_publica }),
  revokeKey: (fp: string) => api.post<TrustedKey>(`/borda/chaves/${encodeURIComponent(fp)}/revogar`),
  packages: () => api.get<PackageInfo[]>("/borda/pacotes"),
  exportData: async (no?: string) => {
    const r = await rawPost(`/borda/pacotes/dados${no ? `?no=${encodeURIComponent(no)}` : ""}`);
    return saveBlob(r, await r.blob());
  },
  importPackage: async (file: File) => (await rawPost("/borda/pacotes/importar", file)).json() as Promise<Record<string, unknown>>,
  buildUpdate: async (file: File, versao: string, notas: string) => {
    const qs = new URLSearchParams({ versao, notas, arquivo: file.name.replace(/[^\w.-]/g, "_") || "artefato.bin" });
    const r = await rawPost(`/borda/pacotes/atualizacao?${qs}`, file);
    return saveBlob(r, await r.blob());
  },
  install: (id: string) => api.post<Record<string, unknown>>(`/borda/pacotes/${encodeURIComponent(id)}/instalar`),
};

// --------------------------------------------------------------------------- cenário do posto de comando
export interface DemoObject {
  id: string; tipo: string; nome: string; propriedades: Record<string, unknown>; marcacoes: string[];
}

export interface DemoState {
  existe: boolean; simulado: boolean;
  central: {
    no: EdgeState; objetos: DemoObject[];
    acoes_do_posto: { id: number; acao: string; usuario: string; em: string; justificativa: string }[];
    ia_do_posto: AIRun[]; propostas_do_posto: AIProposal[]; conflitos: Conflict[]; borda: NodeInfo | null;
  };
  posto?: {
    no: EdgeState; objetos: DemoObject[]; fila: ChangeRec[]; propostas: AIProposal[]; execucoes: AIRun[];
    conflitos: Conflict[];
  };
}

export const posto = {
  state: () => api.get<DemoState>("/posto-demo"),
  create: () => api.post<DemoState>("/posto-demo/criar"),
  reset: () => api.post<Record<string, unknown>>("/posto-demo/recomecar"),
  link: (conexao: boolean, banda_baixa?: boolean) => api.post("/posto-demo/conexao", { conexao, banda_baixa }),
  plan: () => api.post<{ motor: string; answer: string; propostas: AIProposal[] }>("/posto-demo/planejar"),
  approve: (id: number, nota = "") => api.post<AIProposal>(`/posto-demo/propostas/${id}/aprovar`, { nota }),
  reject: (id: number, nota: string) => api.post<AIProposal>(`/posto-demo/propostas/${id}/rejeitar`, { nota }),
  centralUpdate: () => api.post<DemoState>("/posto-demo/central/atualizar"),
  sync: () => api.post<SyncResult>("/posto-demo/sincronizar"),
  media: () => api.post<{ pacote: string; bytes: number; registros: number; importacao: Record<string, unknown> }>("/posto-demo/pendrive"),
  resolve: (id: number, decisao: "manter" | "trocar" | "somar") => api.post<Conflict>(`/posto-demo/conflitos/${id}/resolver`, { decisao }),
};

export const fmtValue = (v: unknown) =>
  v === null || v === undefined ? "—" : typeof v === "object" ? JSON.stringify(v) : String(v);

export const fmtBytes = (n: number) =>
  n < 1024 ? `${n} B` : n < 1024 * 1024 ? `${(n / 1024).toFixed(1)} kB` : `${(n / 1024 / 1024).toFixed(1)} MB`;
