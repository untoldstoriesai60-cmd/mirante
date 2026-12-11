import { useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Send, Square } from "lucide-react";
import { api } from "../lib/api";
import { useAsync } from "../lib/hooks";
import { Badge, Button, Page } from "../components/ui";

interface Msg {
  role: "user" | "assistant";
  content: string;
  refs?: { type: string; id: string; name: string; url?: string }[];
  error?: string;
}

const SUGGESTIONS = [
  "Qual é a situação das queimadas no Pará e quais usinas estão mais expostas?",
  "Resuma o cenário macroeconômico atual com Selic, IPCA e dólar.",
  "Quais portos escoam a produção do Mato Grosso?",
  "Que eventos naturais recentes podem afetar a infraestrutura brasileira?",
];

export default function Copilot() {
  const [params] = useSearchParams();
  const caseId = params.get("case");
  return <Chat key={caseId} caseId={caseId} />;
}

function Chat({ caseId }: { caseId: string | null }) {
  const status = useAsync(() => api.get<{ online: boolean; chat_model: string; models: string[]; error?: string }>("/ai/status"), []);
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const abort = useRef<AbortController | null>(null);
  const endRef = useRef<HTMLDivElement>(null);

  const ask = async (question: string) => {
    if (!question.trim() || busy) return;
    const history = msgs.map(({ role, content }) => ({ role, content }));
    setMsgs((m) => [...m, { role: "user", content: question }, { role: "assistant", content: "" }]);
    setInput("");
    setBusy(true);
    abort.current = new AbortController();
    const update = (fn: (m: Msg) => Msg) => setMsgs((all) => [...all.slice(0, -1), fn(all[all.length - 1])]);
    try {
      await api.stream("/ai/chat", { question, history, case_id: caseId }, (ev, data) => {
        if (ev === "refs") update((m) => ({ ...m, refs: data as Msg["refs"] }));
        if (ev === "token") update((m) => ({ ...m, content: m.content + (data as string) }));
        if (ev === "error") update((m) => ({ ...m, error: data as string }));
        endRef.current?.scrollIntoView({ behavior: "smooth" });
      }, abort.current.signal);
    } catch (e) {
      if (!(e instanceof DOMException)) update((m) => ({ ...m, error: String(e) }));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Page
      title="AI Copilot"
      subtitle={caseId ? "Confira as evidências e revise a análise antes de decidir." : "Assistente contextual com o modelo configurado no Ollama."}
      actions={
        <Badge color={status.data?.online ? "#22c55e" : "#ef4444"}>
          {status.data?.online ? `Ollama · ${status.data.chat_model}` : "Ollama offline"}
        </Badge>
      }
    >
      {caseId && <Link to={`/cases/${caseId}`}>← Voltar ao caso #{caseId}</Link>}
      <div className="chat">
        <div className="messages">
          {caseId && msgs.length === 0 && (
            <div className="row wrap gap">
              <Button variant="primary" onClick={() => ask("Resuma as evidências, as lacunas e o histórico do caso.")}>
                Gerar resumo do caso #{caseId}
              </Button>
              <span className="muted small">O resumo dos registros também funciona sem o Ollama.</span>
            </div>
          )}
          {!caseId && msgs.length === 0 && (
            <div className="stack" style={{ maxWidth: 760 }}>
              <span className="muted">
                O copiloto recupera entidades, indicadores e eventos da base local (RAG) e responde com o modelo configurado.
                {!status.data?.online && " Instale o Ollama e rode `ollama pull qwen2.5:7b` para ativá-lo."}
              </span>
              <div className="suggestions">
                {SUGGESTIONS.map((s) => (
                  <button key={s} className="btn btn-sm suggestion" onClick={() => ask(s)}>{s}</button>
                ))}
              </div>
            </div>
          )}
          {msgs.map((m, i) => (
            <div key={i} className={`msg ${m.role}`}>
              {m.content || (m.role === "assistant" && busy && i === msgs.length - 1 ? "…" : "")}
              {m.error && <div className="error-box" style={{ marginTop: 8 }}>{m.error}</div>}
              {m.refs && m.refs.length > 0 && (
                <div className="row wrap gap-sm" style={{ marginTop: 10 }}>
                  <span className="muted small">Contexto:</span>
                  {m.refs.slice(0, 8).map((r) =>
                    r.type === "entity" ? (
                      <Link key={r.id} to={`/entity/${encodeURIComponent(r.id)}`} className="badge">{r.name}</Link>
                    ) : (
                      <a key={r.type + r.id} href={r.url} target="_blank" rel="noreferrer" className="badge ellipsis" style={{ maxWidth: 240 }}>{r.name}</a>
                    ),
                  )}
                </div>
              )}
            </div>
          ))}
          <div ref={endRef} />
        </div>
        <form className="composer" onSubmit={(e) => { e.preventDefault(); ask(input); }}>
          <textarea
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); ask(input); } }}
            placeholder="Pergunte sobre infraestrutura, economia, clima, riscos… (Enter envia, Shift+Enter quebra linha)"
          />
          {busy ? (
            <Button variant="danger" onClick={() => abort.current?.abort()}><Square size={15} /> Parar</Button>
          ) : (
            <Button type="submit" variant="primary"><Send size={15} /> Enviar</Button>
          )}
        </form>
      </div>
    </Page>
  );
}
