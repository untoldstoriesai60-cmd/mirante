import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Play, Plus } from "lucide-react";
import { api } from "../lib/api";
import type { Projects, Project } from "../lib/cases";
import { useAsync } from "../lib/hooks";
import { base, failure, saveFile, type Entry, type Listing } from "../lib/research";
import { fmt, fmtDate, fmtDateTime } from "../lib/format";
import { SeriesPicker } from "../components/PipelineBuilder";
import { Badge, Button, Card, ErrorBox, Page } from "../components/ui";

interface Check {
  question: string;
  indicator: string;
  entity: string;
}
interface Result {
  status: "matched" | "missed" | "no_data";
  rank: number | null;
  expected?: { date: string; value: number };
  evidence: { id: string; source: string; fact: string; run_id?: number }[];
}
interface Report {
  checked_at: string;
  results: Result[];
}
const empty = { question: "", indicator: "", entity: "pais:BR" };
const states = {
  matched: "Encontrou a evidência",
  missed: "Evidência ausente",
  no_data: "Sem dados para comparar",
};

type Trial = Entry & { score: number; total: number; title: string; suite: string };
type ObservationTest = Trial & { payload: Report & { cases: Check[] } };
export default function Evaluations() {
  const data = useAsync(() => api.get<Projects>("/projects"));
  const [params, setParams] = useSearchParams();
  const projects = data.data?.projects ?? [];
  const project = params.has("project")
    ? projects.find((p) => p.id === Number(params.get("project")))
    : projects[0];
  return (
    <Page
      title="Avaliações"
      subtitle="Confira se a busca do Assistente encontra as evidências esperadas antes de usar um modelo."
      actions={
        <select
          aria-label="Projeto de avaliações"
          value={project?.id ?? ""}
          onChange={(e) => setParams({ project: e.target.value })}
        >
          {!project && <option value="">Escolher projeto</option>}
          {projects.map((p) => (
            <option value={p.id} key={p.id}>
              {p.name}
            </option>
          ))}
        </select>
      }
    >
      <ErrorBox error={data.error} />
      {!data.loading && <Tests project={project} key={project?.id} />}
    </Page>
  );
}

function Tests({ project }: { project?: Project }) {
  const [params] = useSearchParams();
  const root = project ? base(project.id) : "";
  const history = useAsync(
    () => (project ? api.get<Listing<Trial>>(root + "/history/retrieval") : Promise.resolve(undefined)),
    [root],
  );
  const [current, pick] = useState<ObservationTest>();
  const [before, compare] = useState<ObservationTest>();
  const [baseline, select] = useState(0);
  const [reading, read] = useState(false);
  const others = (history.data?.items ?? []).filter(
    (t) => t.suite === current?.suite && t.id !== current?.id,
  );
  async function load(id: number, previous = false) {
    setError("");
    if (previous) {
      select(id);
      compare(undefined);
    }
    if (!id) {
      if (!previous) change([{ ...empty }]);
      return;
    }
    read(true);
    try {
      const result = await api.get<ObservationTest>(root + "/history/retrieval/" + id);
      if (previous) compare(result);
      else {
        pick(result);
        setChecks(result.payload.cases);
        setReport(result.payload);
        select(0);
        compare(undefined);
      }
    } catch (e) {
      setError(failure(e));
    } finally {
      read(false);
    }
  }
  const [checks, setChecks] = useState<Check[]>([
    { ...empty, indicator: params.get("indicator") || "", entity: params.get("entity") || "pais:BR" },
  ]);
  const [report, setReport] = useState<Report>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const change = (next: Check[]) => {
    select(0);
    compare(undefined);
    pick(undefined);
    setChecks(next);
    setReport(undefined);
    setError("");
  };
  async function run(keep = false) {
    setBusy(true);
    setError("");
    setReport(undefined);
    try {
      if (!keep) {
        pick(undefined);
        select(0);
        compare(undefined);
        setReport(await api.post<Report>("/ai/evaluate", { checks }));
      } else {
        const saved = await api.post<Trial>(root + "/retrieval", { checks });
        history.reload();
        const last =
          current?.suite === saved.suite
            ? current.id
            : history.data?.items.find((t) => t.suite === saved.suite)?.id;
        await load(saved.id);
        if (last) await load(last, true);
      }
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <div className="reference-note">
        O teste usa apenas o texto de cada pergunta para buscar evidências na base local. O indicador e a
        entidade servem para conferir se o resultado inclui a observação mais recente. Este teste funciona sem
        Ollama e avalia apenas a busca.
      </div>
      <ErrorBox error={error || history.error} />
      {project && (
        <Card
          title="Histórico da busca"
          extra={<Link to={"/ia/laboratorio?project=" + project.id}>Laboratório de IA</Link>}
        >
          <div className="row wrap gap">
            <label>
              Execução salva
              <select
                aria-label="Execução salva"
                style={{ maxWidth: "min(380px,65vw)" }}
                disabled={busy || reading}
                value={current?.id ?? 0}
                onChange={(e) => load(Number(e.target.value))}
              >
                <option value={0}>Novo teste</option>
                {history.data?.items.map((t) => (
                  <option key={t.id} value={t.id}>
                    #{t.id} · {t.score}/{t.total} · {t.title}
                  </option>
                ))}
              </select>
            </label>
            {current && (
              <>
                <label>
                  Comparar busca com
                  <select
                    disabled={busy || reading}
                    value={baseline}
                    onChange={(e) => load(Number(e.target.value), true)}
                  >
                    <option value={0}>Sem comparação</option>
                    {others.map((t) => (
                      <option key={t.id} value={t.id}>
                        #{t.id} · {t.score}/{t.total} · {fmtDateTime(t.at)}
                      </option>
                    ))}
                  </select>
                </label>
                <Button small onClick={() => saveFile("busca-" + current.id, current)}>
                  Exportar busca
                </Button>
              </>
            )}
          </div>
          <p className="small muted">
            Últimas 50 execuções do projeto. Compare baterias idênticas para detectar mudanças na posição,
            data ou valor da evidência.
          </p>
        </Card>
      )}
      {report && (
        <div className="row spread wrap gap" role="status">
          <strong>
            Evidências encontradas · {report.results.filter((v) => v.status === "matched").length} de{" "}
            {checks.length}
          </strong>
          <span className="muted small">{fmtDateTime(report.checked_at)}</span>
        </div>
      )}
      {checks.map((c, i) => {
        const update = (fields: Partial<Check>) =>
          change(checks.map((v, j) => (i === j ? { ...v, ...fields } : v)));
        const result = report?.results[i];
        const prior = before?.suite === current?.suite ? before?.payload.results[i] : undefined;
        return (
          <Card
            key={i}
            title={`Teste ${i + 1}`}
            extra={
              checks.length > 1 && (
                <Button disabled={busy} small onClick={() => change(checks.filter((_, j) => i !== j))}>
                  Remover
                </Button>
              )
            }
          >
            <fieldset className="stack eval-fields" disabled={busy || reading}>
              <label>
                Pergunta
                <input
                  placeholder="Ex. Qual foi a última medição de produção no Pará?"
                  value={c.question}
                  maxLength={500}
                  onChange={(e) => update({ question: e.target.value })}
                />
              </label>
              <div className="row gap wrap controls">
                <SeriesPicker
                  indicator={c.indicator}
                  entity={c.entity}
                  set={(indicator, entity) => update({ indicator, entity })}
                />
              </div>
            </fieldset>
            {result && (
              <div className="stack eval-result">
                <div className="row wrap gap">
                  <Badge color={result.status === "matched" ? "#4ade80" : "#fbbf24"}>
                    {states[result.status]}
                  </Badge>
                  {result.expected && (
                    <span>
                      Esperado · {fmtDate(result.expected.date)} · {fmt(result.expected.value, 8)}
                    </span>
                  )}
                  {result.rank && <span>Posição [{result.rank}]</span>}
                  <Link
                    to={`/nucleo/linhagem?${new URLSearchParams({ indicator: c.indicator, entity: c.entity })}`}
                  >
                    Conferir linhagem
                  </Link>
                </div>
                {prior && (
                  <div className="reference-note">
                    Execução #{before?.id} · {states[prior.status]} · posição {prior.rank ?? "—"}
                    {prior.expected &&
                      " · " + fmtDate(prior.expected.date) + " · " + fmt(prior.expected.value, 8)}
                    <br />
                    {prior.expected?.date !== result.expected?.date ||
                    prior.expected?.value !== result.expected?.value
                      ? "O dado de referência mudou. Confira a linhagem."
                      : prior.status === "matched" && result.status !== "matched"
                        ? "Regressão na busca."
                        : prior.status !== "matched" && result.status === "matched"
                          ? "A busca passou a localizar o dado."
                          : "Referência sem alteração."}
                  </div>
                )}
                {result.evidence.map((ref) => (
                  <div key={ref.id} className="row gap wrap small">
                    <span>
                      {ref.fact} · {ref.source}
                    </span>
                    {ref.run_id && <Link to={`/data?run=${ref.run_id}`}>Coleta #{ref.run_id}</Link>}
                  </div>
                ))}
              </div>
            )}
          </Card>
        );
      })}
      <div className="row gap wrap">
        <Button disabled={reading || busy || checks.length >= 5} onClick={() => change([...checks, empty])}>
          <Plus size={15} /> Adicionar teste
        </Button>
        <Button
          variant="primary"
          disabled={reading || busy || checks.some((c) => !c.indicator || !c.question.trim())}
          onClick={() => run()}
        >
          <Play size={15} /> {busy ? "Verificando…" : "Executar testes"}
        </Button>
        {project?.can_edit && (
          <Button
            disabled={reading || busy || checks.some((c) => !c.indicator || !c.question.trim())}
            onClick={() => run(true)}
          >
            Executar e salvar no projeto
          </Button>
        )}
        <span className="small muted">
          {checks.length} de 5 · Salvar compartilha perguntas, referências e resultados com o projeto. O teste
          simples é temporário.
        </span>
      </div>
    </>
  );
}
