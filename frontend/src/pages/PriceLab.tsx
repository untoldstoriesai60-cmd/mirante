import { useRef, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { ArrowUpRight, Check, Play, Plus, Send, Trash2, X } from "lucide-react";
import { api } from "../lib/api";
import { useAsync } from "../lib/hooks";
import { Button, ErrorBox, Loading } from "../components/ui";
import { fmtDateTime } from "../lib/format";
import {
  base,
  failure,
  material,
  money,
  options,
  path,
  saveFile,
  type Props,
  type Saved,
  type Test,
  type Engine,
  type Answer,
  type Listing,
  type Trial,
  type Run,
} from "../lib/research";

type Desk = Props & { saved: Saved };
type Mode = Desk & { engine: Engine; busy: boolean; setBusy: (flag: boolean) => void };

function Evidence({ answer, project, catalog, saved }: Desk & { answer: Answer }) {
  const labels: Record<string, string> = {
    ...options,
    guard: "Limite de escopo",
    invalid: "Resposta inválida",
    term: "Terminologia de compras",
    guided: "Ollama · com exemplos",
  };
  return (
    <div className="rs-answer">
      <div className="row wrap gap">
        <b>{catalog.intents[answer.intent]}</b>
        <span className="rs-tag">{labels[answer.mode]}</span>
      </div>
      <p>{answer.text}</p>
      <small>{answer.context}</small>
      <div className="row gap wrap">
        {answer.references.map((id) => {
          const row = saved.payload.batch.rows.find((r) => r.id === id);
          return (
            <Link className="rs-ref" key={id} to={path(project.id, saved.id) + "&linha=" + id}>
              {row?.location} · {id}
              <ArrowUpRight size={12} />
            </Link>
          );
        })}
      </div>
      {answer.reference_count > answer.references.length && (
        <small>
          Primeiras {answer.references.length} de {answer.reference_count} referências. Abra a memória para
          ver todas.
        </small>
      )}
    </div>
  );
}

function Ask(props: Mode) {
  const { catalog, project, busy, setBusy, saved, engine } = props;
  const [question, change] = useState(catalog.examples[0].question);
  const [answer, setAnswer] = useState<Answer>();
  const [error, setError] = useState("");
  async function submit(e: FormEvent) {
    e.preventDefault();
    setError("");
    setAnswer(undefined);
    setBusy(true);
    try {
      setAnswer(
        await api.post<Answer>(base(project.id) + "/studies/" + saved.id + "/ask", { question, engine }),
      );
    } catch (e) {
      setError(failure(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="rs-panel rs-pad stack">
      <h2>Consultar a memória</h2>
      <form className="stack" onSubmit={submit}>
        <div className="row gap wrap">
          {catalog.examples.slice(0, 4).map((ex) => (
            <Button
              small
              key={ex.expected}
              disabled={busy}
              onClick={() => {
                change(ex.question);
                setAnswer(undefined);
              }}
            >
              {catalog.intents[ex.expected]}
            </Button>
          ))}
        </div>
        <label>
          Pergunta
          <textarea
            value={question}
            rows={2}
            minLength={3}
            required
            maxLength={400}
            disabled={busy}
            onChange={(e) => {
              change(e.target.value);
              setAnswer(undefined);
            }}
          />
        </label>
        <div>
          <Button type="submit" variant="primary" disabled={busy}>
            <Send size={14} />
            {busy ? "Consultando…" : "Perguntar"}
          </Button>
        </div>
      </form>
      <ErrorBox error={error} />
      {answer && <Evidence {...props} answer={answer} />}
      <small>
        Uma consulta por pergunta, sempre sobre o recorte acima. Confira a categoria escolhida. O assistente
        não compara municípios. Para alterar o recorte, abra uma nova pesquisa. As perguntas avulsas não
        entram no histórico do laboratório.
      </small>
    </div>
  );
}

function Compared({ current, previous, ...props }: Desk & { current: Run; previous?: Run }) {
  const [index, choose] = useState(0);
  const { catalog } = props;
  const rows = current.payload.rows;
  const prev = previous?.payload.rows;
  const regressed = prev ? rows.filter((r, i) => !r.passed && prev[i].passed).length : 0;
  const better = prev ? rows.filter((r, i) => r.passed && !prev[i].passed).length : 0;
  const badge = (a: Answer) => (
    <span className={"rs-grade " + (a.passed ? "" : "miss")}>
      {a.passed ? <Check size={13} /> : <X size={13} />}
      {catalog.intents[a.intent]}
    </span>
  );
  return (
    <section className="rs-panel">
      <div className="rs-head">
        <h2>
          Execução #{current.id} · {current.score}/{current.total} acertos
        </h2>
        <Button small onClick={() => saveFile("bateria-" + current.id, current)}>
          Exportar execução
        </Button>
      </div>
      <div className="rs-pad">
        <div className="row gap wrap">
          <b>
            {current.model} · {options[current.payload.engine]}
          </b>
          <span>
            {fmtDateTime(current.at)} · {current.author}
          </span>
        </div>
        {previous && (
          <p>
            Comparação com #{previous.id} · {previous.model} · {options[previous.payload.engine]} ·{" "}
            {previous.score}/{previous.total} acertos · melhorias · {better} · regressões · {regressed}.
          </p>
        )}
        <small>
          Palavras-chave · {rows.filter((r) => r.mode === "rules").length} · Escopo ·{" "}
          {rows.filter((r) => r.mode === "guard").length} · Terminologia ·{" "}
          {rows.filter((r) => r.mode === "term").length} · Modelo ·{" "}
          {rows.filter((r) => ["ollama", "guided", "invalid"].includes(r.mode)).length} ·{" "}
          {rows.filter((r) => r.mode === "invalid").length} saídas inválidas · {current.payload.version}
        </small>
      </div>
      <div className="rs-scroll">
        <table aria-label="Comparação de execuções">
          <thead>
            <tr>
              <th>Teste</th>
              <th>Esperado</th>
              {previous && <th>#{previous.id}</th>}
              <th>#{current.id}</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r, i) => (
              <tr key={i} className={i === index ? "chosen" : ""} onClick={() => choose(i)}>
                <td>
                  <button onClick={() => choose(i)}>{r.question}</button>
                </td>
                <td>{catalog.intents[r.expected]}</td>
                {prev && <td>{badge(prev[i])}</td>}
                <td>{badge(r)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="rs-pad stack">
        <h3>Resultado do teste {index + 1}</h3>
        <Evidence {...props} answer={rows[index]} />
        <small>Configuração · {current.payload.configuration}</small>
      </div>
    </section>
  );
}

function Suite(props: Mode) {
  const { catalog, saved, project, engine, busy, setBusy } = props;
  const root = base(project.id);
  const [cases, change] = useState<Test[]>(catalog.examples);
  const picker = useRef<HTMLInputElement>(null);
  const [notice, setNotice] = useState("");
  const valid = (list: Test[]) =>
    Array.isArray(list) &&
    list.length > 0 &&
    list.length <= 8 &&
    list.every(
      (t) =>
        t &&
        typeof t.question === "string" &&
        t.question.trim().length >= 3 &&
        t.question.length <= 400 &&
        !t.question.includes("\0") &&
        typeof t.expected === "string" &&
        Object.hasOwn(catalog.intents, t.expected),
    ) &&
    new Set(list.map((t) => t.question.trim().toLocaleLowerCase("pt-BR"))).size === list.length;
  async function openTests(file?: File) {
    if (!file) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      if (file.size > 32768) throw Error();
      const pack = JSON.parse(await file.text());
      if (pack.format !== "mirante.perguntas-precos/v1" || !valid(pack.cases)) throw Error();
      change(pack.cases.map(({ question, expected }: Test) => ({ question, expected })));
      setNotice("Perguntas abertas. Confira o texto e o gabarito antes de executar.");
    } catch {
      setError("Arquivo inválido. Use uma bateria JSON com 1 a 8 perguntas distintas e até 32 KB.");
    } finally {
      setBusy(false);
    }
  }
  const [error, setError] = useState("");
  const [selected, select] = useState<number>();
  const [baseline, setBaseline] = useState<number>();
  const history = useAsync(
    () => api.get<Listing<Trial>>(root + "/history/trial", { study: saved.id }),
    [root, saved.id],
  );
  const entries = history.data?.items.filter((t) => t.study === saved.id) ?? [];
  const focus = selected ?? entries[0]?.id;
  const current = useAsync(
    () => (focus ? api.get<Run>(root + "/history/trial/" + focus) : Promise.resolve(undefined)),
    [focus],
  );
  const others = entries.filter(
    (t) => t.id !== focus && t.suite === current.data?.suite && t.digest === saved.digest,
  );
  const compare = baseline ?? others.find((t) => t.id < (focus || 0))?.id;
  const previous = useAsync(
    () => (compare ? api.get<Run>(root + "/history/trial/" + compare) : Promise.resolve(undefined)),
    [compare],
  );
  function update(i: number, diff: Partial<Test>) {
    change(cases.map((t, j) => (i === j ? { ...t, ...diff } : t)));
  }
  async function run() {
    setBusy(true);
    setNotice("");
    setError("");
    try {
      const next = await api.post<Trial>(root + "/studies/" + saved.id + "/test", { engine, cases });
      select(next.id);
      setBaseline(undefined);
      history.reload();
    } catch (e) {
      setError(failure(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      {project.can_edit && (
        <section className="rs-panel rs-pad stack">
          <div className="row gap spread wrap">
            <h2>Bateria de perguntas</h2>
            <div className="row gap wrap">
              <input
                ref={picker}
                hidden
                type="file"
                accept=".json,application/json"
                aria-label="Arquivo de perguntas"
                onChange={(e) => {
                  openTests(e.target.files?.[0]);
                  e.target.value = "";
                }}
              />
              <Button small disabled={busy} onClick={() => picker.current?.click()}>
                Abrir perguntas
              </Button>
              <Button
                small
                disabled={busy || !valid(cases)}
                onClick={() => saveFile("perguntas-precos", { format: "mirante.perguntas-precos/v1", cases })}
              >
                Baixar perguntas
              </Button>
            </div>
          </div>
          {notice && (
            <div role="status" className="rs-callout">
              {notice}
            </div>
          )}
          <span>
            Defina o tipo de consulta esperado para cada pergunta. O modelo recebe só as instruções e a
            pergunta. O arquivo de perguntas contém o texto e o gabarito, sem os dados da compra. Antes de
            compartilhar, revise o que escreveu.
          </span>
          <fieldset className="rs-cases" disabled={busy}>
            {cases.map((t, i) => (
              <div key={i}>
                <span>{i + 1}</span>
                <input
                  aria-label={"Pergunta " + (i + 1)}
                  maxLength={400}
                  value={t.question}
                  onChange={(e) => update(i, { question: e.target.value })}
                />
                <select
                  aria-label={"Esperado " + (i + 1)}
                  value={t.expected}
                  onChange={(e) => update(i, { expected: e.target.value })}
                >
                  {Object.entries(catalog.intents).map(([k, title]) => (
                    <option key={k} value={k}>
                      {title}
                    </option>
                  ))}
                </select>
                <button
                  className="btn btn-sm"
                  aria-label={"Remover pergunta " + (i + 1)}
                  disabled={cases.length === 1}
                  onClick={() => change(cases.filter((_, j) => i !== j))}
                >
                  <Trash2 size={14} />
                </button>
              </div>
            ))}
          </fieldset>
          <div className="row gap wrap">
            <Button
              small
              disabled={busy || cases.length >= 8}
              onClick={() => change([...cases, { question: "", expected: "unknown" }])}
            >
              <Plus size={14} />
              Adicionar pergunta
            </Button>
            <Button small disabled={busy} onClick={() => change(catalog.examples)}>
              Usar exemplos
            </Button>
            <Button small disabled={busy} onClick={() => change(catalog.challenge)}>
              Testar outras formulações
            </Button>
            <Button variant="primary" disabled={busy || !valid(cases)} onClick={run}>
              <Play size={14} />
              {busy ? "Avaliando…" : "Executar e guardar"}
            </Button>
          </div>
          <small>
            Use perguntas distintas de 3 a 400 caracteres. As perguntas e os resultados ficam no projeto.
            Evite informações pessoais. Um acerto mede a escolha da consulta, sem avaliar a qualidade dos
            dados nem a redação.
          </small>
        </section>
      )}
      <ErrorBox error={error || current.error || history.error || previous.error} />
      {history.loading && <Loading />}
      {entries.length > 0 && (
        <div className="rs-panel rs-pad stack">
          <div className="rs-inputs">
            <label>
              Execução
              <select
                disabled={busy}
                value={focus}
                onChange={(e) => {
                  select(Number(e.target.value));
                  setBaseline(undefined);
                }}
              >
                {entries.map((t) => (
                  <option key={t.id} value={t.id}>
                    #{t.id} · {t.model} · {t.score}/{t.total}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Comparar com
              <select
                disabled={busy}
                value={compare || 0}
                onChange={(e) => setBaseline(Number(e.target.value))}
              >
                <option value={0}>Sem comparação</option>
                {others.map((t) => (
                  <option key={t.id} value={t.id}>
                    #{t.id} · {t.model} · {t.score}/{t.total}
                  </option>
                ))}
              </select>
            </label>
            {project.can_edit && (
              <Button
                disabled={!current.data || busy}
                onClick={() => current.data && change(current.data.payload.cases)}
              >
                Reutilizar perguntas
              </Button>
            )}
          </div>
          <small>
            São exibidas até 50 execuções desta memória. A comparação exige perguntas, ordem e gabarito
            idênticos.
          </small>
        </div>
      )}
      {current.data && current.data.id === focus && (
        <Compared
          key={focus}
          {...props}
          current={current.data}
          previous={
            previous.data?.id === compare && previous.data?.suite === current.data.suite
              ? previous.data
              : undefined
          }
        />
      )}
      {!entries.length && !history.loading && <p>Nenhuma bateria executada para esta memória.</p>}
    </>
  );
}
export default function PriceLab(props: Desk) {
  const { project, saved } = props;
  const [tab, setTab] = useState<"ask" | "tests">("ask");
  const [engine, change] = useState<Engine>("rules");
  const [busy, setBusy] = useState(false);
  const params = { ...props, engine, busy, setBusy };
  return (
    <>
      <section className="rs-panel rs-pad stack">
        <div className="row spread gap wrap">
          <div className="stack">
            <div className="rs-kicker">Memória #{saved.id} · contexto fixo</div>
            <h2>{material(saved)}</h2>
            <span>
              {saved.payload.batch.rows.find((r) => r.city === saved.payload.filters.city)?.location ??
                "Todos os municípios"}{" "}
              · {saved.uf} · {saved.pack} · {saved.count} compras · mediana {money(saved.median)} ·{" "}
              {saved.payload.filters.quantity} un. planejadas
            </span>
          </div>
          <Link to={path(project.id, saved.id)}>
            Ver os itens no Núcleo <ArrowUpRight size={14} />
          </Link>
        </div>
        <div className="rs-divider" />
        <div className="row gap wrap spread">
          <div className="row gap wrap">
            <Button
              disabled={busy}
              variant={tab === "ask" ? "primary" : "default"}
              onClick={() => setTab("ask")}
            >
              Assistente
            </Button>
            <Button
              disabled={busy}
              variant={tab === "tests" ? "primary" : "default"}
              onClick={() => setTab("tests")}
            >
              Testes e versões
            </Button>
          </div>
          <label>
            Interpretação da pergunta
            <select
              disabled={busy || !project.can_edit}
              value={engine}
              onChange={(e) => change(e.target.value as Engine)}
            >
              {Object.entries(options).map(([k, name]) => (
                <option key={k} value={k}>
                  {name}
                </option>
              ))}
            </select>
          </label>
        </div>
        <small>
          {engine === "rules"
            ? "Regras locais por palavras-chave, sem modelo."
            : "O Ollama configurado recebe só a pergunta e as instruções. " +
              (engine === "guided"
                ? "Regras locais resolvem termos de compras antes do modelo. As demais perguntas usam instruções com exemplos."
                : "As instruções definem as categorias.")}{" "}
          Os valores e as referências são calculados pelo Núcleo. Perguntas com números ou fora dos limites
          definidos podem ser barradas antes da consulta.
        </small>
      </section>
      {tab === "ask" ? <Ask key={engine} {...params} /> : <Suite {...params} />}
    </>
  );
}
