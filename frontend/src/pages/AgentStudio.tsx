import { useEffect, useState } from "react";
import { Bot, Play, Plus, Save, Trash2 } from "lucide-react";
import { api } from "../lib/api";
import { useAsync, useCanAnalyze, useIsAdmin } from "../lib/hooks";
import type { Agent } from "../lib/types";
import { Badge, Button, Card, ErrorBox, Loading, Page } from "../components/ui";

interface ToolInfo { name: string; description: string }
interface RunResult { answer: string; engine: string; steps: number; trace: { tool: string; args: unknown; result_preview: string }[] }

const BLANK: Omit<Agent, "id"> = { name: "Novo agente", description: "", system_prompt: "Você é um analista…", tools: [], model: null };

export default function AgentStudio() {
  const canAnalyze = useCanAnalyze();
  const admin = useIsAdmin();
  const agents = useAsync(() => api.get<Agent[]>("/agents"), []);
  const tools = useAsync(() => api.get<ToolInfo[]>("/agents/tools"), []);
  const [sel, setSel] = useState<Agent | (Omit<Agent, "id"> & { id?: number }) | null>(null);
  const [task, setTask] = useState("Quais são os 5 ativos de infraestrutura mais expostos a queimadas agora e por quê?");
  const [result, setResult] = useState<RunResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();

  useEffect(() => {
    if (!sel && agents.data?.length) setSel(agents.data[0]);
  }, [agents.data, sel]);

  const save = async () => {
    if (!sel) return;
    setError(undefined);
    try {
      const body = { name: sel.name, description: sel.description, system_prompt: sel.system_prompt, tools: sel.tools, model: sel.model || null };
      const saved = sel.id ? await api.put<Agent>(`/agents/${sel.id}`, body) : await api.post<Agent>("/agents", body);
      setSel(saved);
      agents.reload();
    } catch (e) {
      setError(String(e));
    }
  };

  const remove = async () => {
    if (!sel?.id || !confirm(`Excluir o agente "${sel.name}"?`)) return;
    try {
      await api.del(`/agents/${sel.id}`);
      setSel(agents.data?.find((agent) => agent.id !== sel.id) ?? null);
      setResult(null);
      agents.reload();
    } catch (e) {
      setError(String(e));
    }
  };

  const run = async () => {
    if (!sel?.id) return;
    setBusy(true);
    setResult(null);
    setError(undefined);
    try {
      setResult(await api.post<RunResult>(`/agents/${sel.id}/run`, { task }));
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Page
      title="Agentes"
      subtitle="Agentes com ferramentas sobre a base local, orquestrados com LangGraph e executados pelo modelo do Ollama."
      actions={canAnalyze && <Button onClick={() => { setSel({ ...BLANK }); setResult(null); }}><Plus size={15} /> Novo agente</Button>}
    >
      <ErrorBox error={error ?? agents.error ?? tools.error} />
      <div className="grid editor-grid">
        <Card title="Agentes">
          {agents.loading ? <Loading /> : (
            <div className="list">
              {agents.data?.map((a) => (
                <div key={a.id} className="list-item" style={{ cursor: "pointer" }} onClick={() => { setSel(a); setResult(null); }}>
                  <span className="row gap-sm" style={{ color: sel?.id === a.id ? "var(--accent)" : undefined }}><Bot size={15} /> {a.name}</span>
                </div>
              ))}
            </div>
          )}
        </Card>
        {sel && (
          <div className="stack">
            <Card title="Configuração" extra={canAnalyze && <div className="row gap-sm"><Button small disabled={busy} onClick={save}><Save size={13} /> Salvar</Button>{admin && sel.id && <Button small title="Excluir agente" disabled={busy} variant="danger" onClick={remove}><Trash2 size={13} /></Button>}</div>}>
              <div className="grid g2">
                <label>Nome<input maxLength={120} value={sel.name} onChange={(e) => setSel({ ...sel, name: e.target.value })} /></label>
                <label>Modelo (vazio = padrão)<input value={sel.model ?? ""} placeholder="qwen2.5:7b" onChange={(e) => setSel({ ...sel, model: e.target.value })} /></label>
                <label className="span2">Descrição<input value={sel.description} onChange={(e) => setSel({ ...sel, description: e.target.value })} /></label>
                <label className="span2">Instruções de sistema<textarea rows={4} value={sel.system_prompt} onChange={(e) => setSel({ ...sel, system_prompt: e.target.value })} /></label>
              </div>
              <h3 style={{ margin: "14px 0 8px" }}>Ferramentas habilitadas</h3>
              <div className="grid g2">
                {tools.data?.map((t) => (
                  <label key={t.name} className="inline" title={t.description}>
                    <input
                      type="checkbox"
                      checked={sel.tools.includes(t.name)}
                      onChange={() => setSel({ ...sel, tools: sel.tools.includes(t.name) ? sel.tools.filter((x) => x !== t.name) : [...sel.tools, t.name] })}
                    />
                    <code>{t.name}</code> <span className="muted small ellipsis">{t.description}</span>
                  </label>
                ))}
              </div>
            </Card>
            <Card title="Executar tarefa">
              <div className="stack">
                <textarea aria-label="Tarefa do agente" rows={3} value={task} onChange={(e) => setTask(e.target.value)} />
                <div><Button variant="primary" onClick={run} disabled={!canAnalyze || busy || !sel.id}><Play size={15} /> {busy ? "Executando…" : "Executar agente"}</Button></div>
                {!sel.id && <span className="muted small">Salve o agente antes de executar.</span>}
                {busy && <Loading label="O agente está raciocinando e chamando ferramentas…" />}
                {result && (
                  <>
                    <div className="row gap-sm"><Badge>{result.engine}</Badge><Badge>{result.steps} passos</Badge><Badge>{result.trace.length} chamadas de ferramenta</Badge></div>
                    <div className="msg assistant" style={{ maxWidth: "none" }}>{result.answer || "(sem resposta)"}</div>
                    {result.trace.map((t, i) => (
                      <details key={i}>
                        <summary><code>{t.tool}</code> <span className="muted small">{JSON.stringify(t.args)}</span></summary>
                        <pre className="code">{t.result_preview}</pre>
                      </details>
                    ))}
                  </>
                )}
              </div>
            </Card>
          </div>
        )}
      </div>
    </Page>
  );
}
