import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Play, Plus } from "lucide-react";
import { api } from "../lib/api";
import { fmt, fmtDate, fmtDateTime } from "../lib/format";
import { SeriesPicker } from "../components/PipelineBuilder";
import { Badge, Button, Card, ErrorBox, Page } from "../components/ui";

interface Check { question: string; indicator: string; entity: string }
interface Result {
  status: "matched" | "missed" | "no_data";
  rank: number | null;
  expected?: { date: string; value: number };
  evidence: { id: string; source: string; fact: string; run_id?: number }[];
}
interface Report { checked_at: string; results: Result[] }
const empty = { question: "", indicator: "", entity: "pais:BR" };
const states = { matched: "Encontrou a evidência", missed: "Evidência ausente", no_data: "Sem dados para comparar" };

export default function Evaluations() {
  const [params] = useSearchParams();
  const [checks, setChecks] = useState<Check[]>([{ ...empty, indicator: params.get("indicator") || "",
    entity: params.get("entity") || "pais:BR" }]);
  const [report, setReport] = useState<Report>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const change = (next: Check[]) => {
    setChecks(next);
    setReport(undefined);
    setError("");
  };
  async function run() {
    setBusy(true);
    setError("");
    setReport(undefined);
    try {
      setReport(await api.post<Report>("/ai/evaluate", { checks }));
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }
  return <Page title="Avaliações" subtitle="Teste se a busca do Copilot encontra os dados esperados antes de enviar uma pergunta ao modelo.">
    <div className="reference-note">
      O teste usa apenas o texto de cada pergunta para buscar evidências na base local. O indicador e a entidade servem para conferir
      se o resultado inclui a observação mais recente. Este teste funciona sem Ollama e avalia apenas a busca.
    </div>
    <ErrorBox error={error} />
    {report && <div className="row spread wrap gap" role="status">
      <strong>Evidências encontradas · {report.results.filter((v) => v.status === "matched").length} de {checks.length}</strong>
      <span className="muted small">{fmtDateTime(report.checked_at)}</span>
    </div>}
    {checks.map((c, i) => {
      const update = (fields: Partial<Check>) => change(checks.map((v, j) => i === j ? { ...v, ...fields } : v));
      const result = report?.results[i];
      return <Card key={i} title={`Teste ${i + 1}`} extra={checks.length > 1 &&
        <Button disabled={busy} small onClick={() => change(checks.filter((_, j) => i !== j))}>Remover</Button>}>
        <fieldset className="stack eval-fields" disabled={busy}>
          <label>Pergunta<input placeholder="Ex. Qual foi a última medição de produção no Pará?" value={c.question}
            maxLength={500} onChange={(e) => update({ question: e.target.value })} /></label>
          <div className="row gap wrap controls">
            <SeriesPicker indicator={c.indicator} entity={c.entity} set={(indicator, entity) => update({ indicator, entity })} />
          </div>
        </fieldset>
        {result && <div className="stack eval-result">
          <div className="row wrap gap">
            <Badge color={result.status === "matched" ? "#4ade80" : "#fbbf24"}>{states[result.status]}</Badge>
            {result.expected && <span>Esperado · {fmtDate(result.expected.date)} · {fmt(result.expected.value, 8)}</span>}
            {result.rank && <span>Posição [{result.rank}]</span>}
            <Link to={`/nucleo/linhagem?${new URLSearchParams({ indicator: c.indicator, entity: c.entity })}`}>Conferir linhagem</Link>
          </div>
          {result.evidence.map((ref) => <div key={ref.id} className="row gap wrap small">
            <span>{ref.fact} · {ref.source}</span>
            {ref.run_id && <Link to={`/data?run=${ref.run_id}`}>Coleta #{ref.run_id}</Link>}
          </div>)}
        </div>}
      </Card>;
    })}
    <div className="row gap wrap">
      <Button disabled={busy || checks.length >= 5} onClick={() => change([...checks, empty])}><Plus size={15} /> Adicionar teste</Button>
      <Button variant="primary" disabled={busy || checks.some((c) => !c.indicator || !c.question.trim())} onClick={run}>
        <Play size={15} /> {busy ? "Verificando…" : "Executar testes"}
      </Button>
      <span className="small muted">{checks.length} de 5 · Os resultados ficam nesta tela até você sair.</span>
    </div>
  </Page>;
}
