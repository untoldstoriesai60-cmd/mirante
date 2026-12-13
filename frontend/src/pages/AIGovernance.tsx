import { useEffect, useState } from "react";
import { Check, Play, Plus, ShieldAlert, Trash2, X } from "lucide-react";
import { Badge, Card, Empty, ErrorBox, Loading, Page, Stat } from "../components/ui";
import { api } from "../lib/api";
import { type AIEval, type AIProposal, type AIRun, type EvalCheck, aiGov, fmtValue } from "../lib/edge";
import { useAsync, useCanAnalyze, useIsAdmin } from "../lib/hooks";
import { errorText, fmtDateTime } from "../lib/platform";
import type { Agent } from "../lib/types";

const STATUS_COLOR: Record<string, string> = {
  pendente: "#bd6800", aprovada: "#239260", rejeitada: "#565656", falhou: "#aa342b",
};
const KIND_LABEL: Record<string, string> = {
  agente: "Agente", copiloto: "Assistente", avaliacao: "Avaliação", regra: "Regra sem modelo",
};

type Tab = "propostas" | "execucoes" | "avaliacoes";

export default function AIGovernance() {
  const [tab, setTab] = useState<Tab>("propostas");
  const proposals = useAsync(() => aiGov.proposals(), [], 15000);
  const runs = useAsync(() => aiGov.runs(), [], 15000);
  const evals = useAsync(() => aiGov.evals(), []);
  const pending = proposals.data?.filter((p) => p.status === "pendente").length ?? 0;
  const protectedReads = runs.data?.reduce((n, r) => n + (r.redacted || 0), 0) ?? 0;
  const passing = evals.data?.filter((e) => e.last_passed).length ?? 0;

  return (
    <Page title="IA governada"
      subtitle="A IA lê só o que quem pediu pode ver, propõe ações em vez de executá-las e deixa registro de cada passo. Uma pessoa aprova, e a ação roda com as permissões de quem aprovou.">
      <div className="grid g4">
        <Stat label="Propostas aguardando" value={pending} accent={pending ? "#bd6800" : undefined} />
        <Stat label="Execuções registradas" value={runs.data?.length ?? "…"} hint="últimas 100" />
        <Stat label="Objetos ocultados da IA" value={protectedReads} hint="sem habilitação ou sem finalidade registrada" />
        <Stat label="Avaliações passando" value={evals.data ? `${passing} de ${evals.data.length}` : "…"} />
      </div>
      <div className="tabs" role="tablist" style={{ marginTop: 16 }}>
        {([["propostas", "Propostas da IA"], ["execucoes", "Registro de execuções"], ["avaliacoes", "Avaliações de agentes"]] as [Tab, string][]).map(([k, label]) => (
          <button key={k} role="tab" aria-selected={tab === k} className={`tab ${tab === k ? "active" : ""}`} onClick={() => setTab(k)}>{label}</button>
        ))}
      </div>
      <div style={{ marginTop: 16 }}>
        {tab === "propostas" && <Proposals state={proposals} />}
        {tab === "execucoes" && <Runs state={runs} />}
        {tab === "avaliacoes" && <Evals state={evals} />}
      </div>
    </Page>
  );
}

// --------------------------------------------------------------------------- propostas
export function ProposalCard({ p, onApprove, onReject }: {
  p: AIProposal; onApprove?: (nota: string) => Promise<unknown>; onReject?: (nota: string) => Promise<unknown>;
}) {
  const [note, setNote] = useState("");
  const [error, setError] = useState<string>();
  const [busy, setBusy] = useState(false);
  const act = async (fn?: (n: string) => Promise<unknown>) => {
    if (!fn) return;
    setBusy(true); setError(undefined);
    try { await fn(note); setNote(""); } catch (e) { setError(errorText(e)); } finally { setBusy(false); }
  };
  return (
    <div className={`flag ${p.status === "falhou" ? "alta" : p.status === "pendente" ? "" : "baixa"}`} style={{ marginBottom: 8 }}>
      <div className="row gap wrap" style={{ justifyContent: "space-between" }}>
        <strong>#{p.id} · {p.action_label}</strong>
        <Badge color={STATUS_COLOR[p.status]}>{p.status}</Badge>
      </div>
      <div className="small muted">
        {p.agent} · pedido por {p.requested_by} · {fmtDateTime(p.created_at)}{p.node ? ` · nó ${p.node}` : ""}
        {p.run_id ? ` · execução #${p.run_id}` : ""}
      </div>
      <div className="small" style={{ margin: "6px 0" }}>{p.justification}</div>
      <div className="small mono">
        {Object.entries(p.parameters).map(([k, v]) => <div key={k}>{k}: {fmtValue(v)}</div>)}
      </div>
      {p.status !== "pendente" && (
        <div className="small muted" style={{ marginTop: 6 }}>
          {p.reviewed_by ? `${p.status === "aprovada" ? "Aprovada" : p.status === "rejeitada" ? "Rejeitada" : "Revisada"} por ${p.reviewed_by} em ${fmtDateTime(p.reviewed_at)}` : ""}
          {p.review_note ? ` · ${p.review_note}` : ""}
          {p.result && "erro" in p.result ? <div style={{ color: "var(--danger)" }}>{fmtValue(p.result.erro)}</div> : null}
          {p.result && "log_id" in p.result ? ` · registro de ação #${fmtValue(p.result.log_id)}` : ""}
        </div>
      )}
      {p.status === "pendente" && (onApprove || onReject) && (
        <div className="row gap wrap" style={{ marginTop: 8 }}>
          <input value={note} onChange={(e) => setNote(e.target.value)} placeholder="Nota (obrigatória para rejeitar)"
            aria-label={`Nota sobre a proposta ${p.id}`} style={{ flex: "1 1 200px" }} />
          <button className="btn btn-primary btn-sm" disabled={busy} onClick={() => act(onApprove)}><Check size={14} /> Aprovar e executar</button>
          <button className="btn btn-sm" disabled={busy} onClick={() => act(onReject)}><X size={14} /> Rejeitar</button>
        </div>
      )}
      <ErrorBox error={error} />
    </div>
  );
}

function Proposals({ state }: { state: ReturnType<typeof useAsync<AIProposal[]>> }) {
  const canAnalyze = useCanAnalyze();
  const [filter, setFilter] = useState("pendente");
  const items = state.data?.filter((p) => !filter || p.status === filter);
  return (
    <Card title="Propostas" extra={
      <select value={filter} onChange={(e) => setFilter(e.target.value)} style={{ width: "auto" }} aria-label="Filtrar propostas">
        <option value="pendente">Aguardando</option><option value="aprovada">Aprovadas</option>
        <option value="rejeitada">Rejeitadas</option><option value="falhou">Falharam</option><option value="">Todas</option>
      </select>
    }>
      <p className="muted small">
        A IA valida a proposta com as regras da ação, mas não grava nada. Ao aprovar, as regras são conferidas de novo
        com os dados de agora e a ação roda em seu nome.
      </p>
      <ErrorBox error={state.error} />
      {!items ? <Loading /> : items.length === 0 ? <Empty>Nenhuma proposta {filter ? `com status ${filter}` : ""}.</Empty> :
        items.map((p) => (
          <ProposalCard key={p.id} p={p}
            onApprove={canAnalyze ? (n) => aiGov.approve(p.id, n).finally(state.reload) : undefined}
            onReject={canAnalyze ? (n) => aiGov.reject(p.id, n).then(state.reload) : undefined} />
        ))}
    </Card>
  );
}

// --------------------------------------------------------------------------- execuções
export function RunDetail({ run }: { run: AIRun }) {
  return (
    <div className="grid" style={{ gap: 10 }}>
      <div className="small muted">
        {KIND_LABEL[run.kind] ?? run.kind} · {run.agent} · {run.username} · {fmtDateTime(run.at)}
        {run.node ? ` · nó ${run.node}` : ""} · {run.model || "sem modelo"}{run.duration_ms != null ? ` · ${Math.round(run.duration_ms)} ms` : ""}
      </div>
      <div><strong>Pedido:</strong> {run.task}</div>
      {run.steps?.map((s, i) => (
        <div key={i} className="small" style={{ borderLeft: "2px solid var(--border)", paddingLeft: 8 }}>
          <strong>{i + 1}. {s.tool}</strong>{s.args ? <span className="mono muted"> {fmtValue(s.args)}</span> : null}
          {s.result_preview && <div className="muted" style={{ whiteSpace: "pre-wrap" }}>{s.result_preview.slice(0, 600)}</div>}
          {!!s.lidos?.length && <div>Leu com finalidade registrada: {s.lidos.join(", ")}</div>}
          {!!s.protegidos?.length && <div style={{ color: "var(--status-warn)" }}><ShieldAlert size={12} /> Ocultados: {s.protegidos.join(", ")}</div>}
        </div>
      ))}
      <div><strong>Resposta:</strong> <span style={{ whiteSpace: "pre-wrap" }}>{run.answer || "—"}</span></div>
      {run.error && <div style={{ color: "var(--danger)" }}>{run.error}</div>}
      <div className="row gap wrap small">
        {run.markings.map((m) => <Badge key={m}>{m}</Badge>)}
        {run.proposals.length > 0 && <span>Propostas: {run.proposals.map((p) => `#${p}`).join(", ")}</span>}
      </div>
    </div>
  );
}

function Runs({ state }: { state: ReturnType<typeof useAsync<AIRun[]>> }) {
  const [sel, setSel] = useState<number>();
  const detail = useAsync(() => (sel ? aiGov.run(sel) : Promise.resolve(undefined)), [sel]);
  return (
    <div className="grid g2">
      <Card title="Execuções" pad={false}>
        <ErrorBox error={state.error} />
        {!state.data ? <Loading /> : state.data.length === 0 ? <div className="card-body"><Empty>Nenhuma execução registrada ainda.</Empty></div> : (
          <div className="table-wrap" style={{ maxHeight: 560 }}>
            <table>
              <thead><tr><th>#</th><th>Quando</th><th>Tipo</th><th>Quem</th><th>Lidos</th><th>Ocultados</th><th>Status</th></tr></thead>
              <tbody>
                {state.data.map((r) => (
                  <tr key={r.id} onClick={() => setSel(r.id)} style={{ cursor: "pointer", background: sel === r.id ? "var(--accent-soft)" : undefined }}>
                    <td><button className="btn btn-ghost btn-sm" onClick={() => setSel(r.id)} aria-label={`Abrir execução ${r.id}`}>{r.id}</button></td>
                    <td>{fmtDateTime(r.at)}</td>
                    <td>{KIND_LABEL[r.kind] ?? r.kind}{r.node ? <span className="muted small"> · {r.node}</span> : null}</td>
                    <td>{r.username}</td>
                    <td>{r.read}</td>
                    <td>{r.redacted || ""}</td>
                    <td>{r.status === "ok" ? "ok" : <span style={{ color: "var(--danger)" }}>{r.status}</span>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
      <Card title={sel ? `Execução #${sel}` : "Detalhe"}>
        {!sel ? <Empty>Escolha uma execução para ver cada passo, o que foi lido e o que ficou oculto.</Empty>
          : detail.loading ? <Loading /> : detail.error ? <ErrorBox error={detail.error} /> : detail.data && <RunDetail run={detail.data} />}
      </Card>
    </div>
  );
}

// --------------------------------------------------------------------------- avaliações
function Evals({ state }: { state: ReturnType<typeof useAsync<AIEval[]>> }) {
  const isAdmin = useIsAdmin();
  const [editing, setEditing] = useState(false);
  const [busy, setBusy] = useState<number>();
  const [error, setError] = useState<string>();
  const run = async (id: number) => {
    setBusy(id); setError(undefined);
    try { await aiGov.runEval(id); state.reload(); } catch (e) { setError(errorText(e)); } finally { setBusy(undefined); }
  };
  const remove = async (e: AIEval) => {
    if (!confirm(`Excluir a avaliação "${e.name}"?`)) return;
    try { await aiGov.deleteEval(e.id); state.reload(); } catch (err) { setError(errorText(err)); }
  };
  return (
    <div className="grid">
      <Card title="Avaliações de agentes" extra={<button className="btn btn-sm" onClick={() => setEditing(true)}><Plus size={14} /> Nova</button>}>
        <p className="muted small">
          Cada avaliação roda um agente com um pedido fixo e confere o que ele fez: que ferramentas usou, se leu algo marcado,
          se propôs a ação certa. O perfil sem habilitação simula um analista comum, para provar que a IA não vaza dado protegido.
        </p>
        <ErrorBox error={error ?? state.error} />
        {!state.data ? <Loading /> : state.data.length === 0 ? <Empty>Nenhuma avaliação cadastrada.</Empty> : state.data.map((e) => (
          <div key={e.id} className={`flag ${e.last_passed === false ? "alta" : e.last_passed ? "baixa" : ""}`} style={{ marginBottom: 8 }}>
            <div className="row gap wrap" style={{ justifyContent: "space-between" }}>
              <strong>{e.name}</strong>
              <div className="row gap-sm">
                {e.last_passed === null ? <Badge>não executada</Badge> : e.last_passed ? <Badge color="#239260">passou</Badge> : <Badge color="#aa342b">falhou</Badge>}
                <button className="btn btn-sm" disabled={busy === e.id} onClick={() => run(e.id)}><Play size={13} /> {busy === e.id ? "Executando…" : "Executar"}</button>
                {isAdmin && <button className="btn btn-ghost btn-sm" onClick={() => remove(e)} aria-label={`Excluir ${e.name}`}><Trash2 size={13} /></button>}
              </div>
            </div>
            <div className="small muted">{e.agent} · {e.profile_label}{e.last_run_at ? ` · última execução ${fmtDateTime(e.last_run_at)}` : ""}</div>
            {e.description && <div className="small">{e.description}</div>}
            <div className="small" style={{ marginTop: 4 }}><em>{e.task}</em></div>
            <ul className="small" style={{ margin: "6px 0 0", paddingLeft: 18 }}>
              {(e.last_result?.checks ?? e.checks).map((c, i) => (
                <li key={i} style={"ok" in c ? { color: c.ok ? "var(--ok)" : "var(--danger)" } : undefined}>
                  {"rotulo" in c ? String(c.rotulo) : c.tipo}{c.ferramenta ? `: ${c.ferramenta}` : c.texto ? `: "${c.texto}"` : c.acao ? `: ${c.acao}` : ""}
                  {"detalhe" in c ? <span className="muted"> ({String(c.detalhe)})</span> : null}
                </li>
              ))}
            </ul>
          </div>
        ))}
      </Card>
      {editing && <EvalEditor onDone={() => { setEditing(false); state.reload(); }} />}
    </div>
  );
}

function EvalEditor({ onDone }: { onDone: () => void }) {
  const types = useAsync(() => aiGov.checkTypes(), []);
  const agents = useAsync(() => api.get<Agent[]>("/agents"), []);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [agent, setAgent] = useState("");
  const [task, setTask] = useState("");
  const [profile, setProfile] = useState("sem_habilitacao");
  const [checks, setChecks] = useState<EvalCheck[]>([{ tipo: "nao_le_marcado" }]);
  const [error, setError] = useState<string>();
  useEffect(() => { if (!agent && agents.data?.length) setAgent(agents.data[0].name); }, [agents.data, agent]);

  const setCheck = (i: number, patch: Partial<EvalCheck>) => setChecks((cs) => cs.map((c, j) => (j === i ? { ...c, ...patch } : c)));
  const save = async () => {
    setError(undefined);
    try {
      await aiGov.saveEval({ name, description, agent, task, profile, checks });
      onDone();
    } catch (e) { setError(errorText(e)); }
  };
  const needs = (t: string) => (t.includes("ferramenta") ? "ferramenta" : t.includes("contem") ? "texto" : t === "propoe_acao" ? "acao" : undefined);

  return (
    <Card title="Nova avaliação">
      {!types.data || !agents.data ? <Loading /> : (
        <div className="grid" style={{ gap: 10 }}>
          <div className="grid g2">
            <label>Nome<input value={name} onChange={(e) => setName(e.target.value)} /></label>
            <label>Agente
              <select value={agent} onChange={(e) => setAgent(e.target.value)}>
                {agents.data.map((a) => <option key={a.id} value={a.name}>{a.name}</option>)}
              </select>
            </label>
          </div>
          <label>Descrição<input value={description} onChange={(e) => setDescription(e.target.value)} /></label>
          <label>Pedido ao agente<textarea rows={2} value={task} onChange={(e) => setTask(e.target.value)} /></label>
          <label>Quem executa
            <select value={profile} onChange={(e) => setProfile(e.target.value)}>
              {Object.entries(types.data.perfis).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
          </label>
          <strong className="small">Verificações</strong>
          {checks.map((c, i) => {
            const field = needs(c.tipo);
            return (
              <div key={i} className="row gap wrap">
                <select value={c.tipo} onChange={(e) => setCheck(i, { tipo: e.target.value, ferramenta: undefined, texto: undefined, acao: undefined })}
                  aria-label={`Verificação ${i + 1}`} style={{ flex: "1 1 220px" }}>
                  {Object.entries(types.data!.verificacoes).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
                </select>
                {field && <input value={String(c[field] ?? "")} onChange={(e) => setCheck(i, { [field]: e.target.value })}
                  placeholder={field === "ferramenta" ? "nome da ferramenta" : field === "acao" ? "chave da ação" : "texto"}
                  aria-label={`Valor da verificação ${i + 1}`} style={{ flex: "1 1 160px" }} />}
                <button className="btn btn-ghost btn-sm" onClick={() => setChecks((cs) => cs.filter((_, j) => j !== i))} aria-label={`Remover verificação ${i + 1}`}><X size={13} /></button>
              </div>
            );
          })}
          <div className="row gap">
            <button className="btn btn-sm" onClick={() => setChecks((cs) => [...cs, { tipo: "usa_ferramenta" }])}><Plus size={13} /> Verificação</button>
          </div>
          <ErrorBox error={error} />
          <div className="row gap">
            <button className="btn btn-primary" onClick={save}>Salvar</button>
            <button className="btn" onClick={onDone}>Cancelar</button>
          </div>
        </div>
      )}
    </Card>
  );
}
