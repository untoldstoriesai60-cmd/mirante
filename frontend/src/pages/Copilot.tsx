import { useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { ArrowUpRight, Send, Square } from "lucide-react";
import { api } from "../lib/api";
import { useAsync } from "../lib/hooks";
import { Badge, Button, Page } from "../components/ui";

interface Msg {
  role: "user" | "assistant";
  content: string;
  refs?: { type: string; id: string; name: string; url?: string; run_id?: number; source?: string; fact?: string; indicator?: string; entity?: string }[];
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
  return <Chat key={params.toString()} caseId={caseId} indicator={params.get("indicator")} entity={params.get("entity") ?? "pais:BR"} />;
}

function Evidence({ message, index }: { message: Msg; index: number }) {
  const { refs, content } = message;
  if (!refs?.length) return <>{content}</>;
  const numbered = !!refs[0].fact;
  const cited = new Set([...content.matchAll(/\[(\d+)\]/g)].map((v) => Number(v[1])));
  const target = (n: number) => `ref-${index}-${n}`;
  const show = (n: number) => {
    const el = document.getElementById(target(n)) as HTMLDetailsElement | null;
    if (el) {
      el.open = true;
      el.scrollIntoView({ block: "nearest" });
    }
  };
  return <>
    {numbered ? content.split(/(\[\d+\])/g).map((part, i) => {
      if (!/^\[\d+\]$/.test(part)) return part;
      const n = Number(part.slice(1, -1));
      return refs[n - 1] ?
        <button className="cite" onClick={() => show(n)} title={refs[n - 1].name} key={i}>{part}</button> :
        <span key={i} style={{ color: "var(--brand)" }}>{part} sem referência</span>;
    }) : content}
    <div className="citations">
      <strong className="small">Evidências consultadas · {refs.length}</strong>
      {refs.map((r, i) => (
        <details key={i} id={target(i + 1)}>
          <summary>
            {numbered && <span className={cited.has(i + 1) ? "cited" : "muted"}>[{i + 1}] </span>}
            {r.name}{r.source && <span className="muted"> · {r.source}</span>}
          </summary>
          {r.fact && <p>{r.fact}</p>}
          <div className="row gap wrap">
            {(r.type === "entity" || r.type === "risk") && <Link to={`/entity/${encodeURIComponent(r.id)}`}>Ficha da entidade</Link>}
            {r.type === "case" && <Link to={`/cases/${r.id}`}>Abrir caso</Link>}
            {r.type === "summary" && <Link to="/atlas">Visão nacional</Link>}
            {r.indicator && r.entity && <Link to={`/analytics?${new URLSearchParams({ indicator: r.indicator, entity: r.entity })}`}>Ver série</Link>}
            {r.run_id && <Link to={`/data?run=${r.run_id}`}>Coleta #{r.run_id}</Link>}
            {r.url && /^https?:\/\//i.test(r.url) && <a href={r.url} target="_blank" rel="noreferrer">Fonte externa ↗</a>}
          </div>
        </details>
      ))}
    </div>
  </>;
}

function Chat({ caseId, indicator, entity }: { caseId: string | null; indicator: string | null; entity: string }) {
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
      await api.stream("/ai/chat", { question, history, case_id: caseId, indicator, entity }, (ev, data) => {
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
      title="Assistente de pesquisa"
      subtitle={caseId ? "Confira as evidências e revise a análise antes de decidir." : "Confira os registros citados antes de usar uma conclusão do modelo."}
      actions={
        <><Link className="btn btn-sm" to="/ia/laboratorio">Laboratório de IA</Link>
        <Badge color={status.data?.online ? "#22c55e" : "#ef4444"}>
          {status.data?.online ? `Ollama · ${status.data.chat_model}` : "Ollama offline"}
        </Badge></>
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
          {indicator && !caseId && <div className="row gap wrap">
            <Badge>{indicator} · {entity}</Badge>
            <Link to="/copilot">Limpar contexto</Link>
            {!msgs.length && <Button onClick={() => ask("Resuma a evolução desta série e cite as datas e os valores disponíveis.")}>Resumir série</Button>}
          </div>}
          {!caseId && !indicator && msgs.length === 0 && (
            <div className="research-start">
              <h2>Consultar a base local</h2>
              <p className="muted">
                {status.data?.online
                  ? "O assistente usa entidades, indicadores e eventos da instalação para responder com o modelo local."
                  : "Com o modelo desligado, a consulta retorna as evidências disponíveis e suas fontes."}
              </p>
              <h3>Exemplos de consulta</h3>
              <div className="suggestions">
                {SUGGESTIONS.map((s) => (
                  <button key={s} className="suggestion" onClick={() => ask(s)}>{s}<ArrowUpRight size={16}/></button>
                ))}
              </div>
            </div>
          )}
          {msgs.map((m, i) => (
            <div key={i} className={`msg ${m.role}`}>
              {!m.content && busy && i === msgs.length - 1 ? "…" : <Evidence message={m} index={i} />}
              {m.error && <div className="error-box" style={{ marginTop: 8 }}>{m.error}</div>}
            </div>
          ))}
          <div ref={endRef} />
        </div>
        <form className="composer" onSubmit={(e) => { e.preventDefault(); ask(input); }}>
          <textarea
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); ask(input); } }}
            aria-label="Pergunta à base local"
            placeholder="Digite sua pergunta. Use Shift + Enter para mudar de linha."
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
