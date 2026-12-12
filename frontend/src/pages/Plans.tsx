import { useState, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { CalendarClock, Download, Plus, RefreshCw } from "lucide-react";
import { AUTH_ENABLED } from "../lib/auth";
import { api, ApiError } from "../lib/api";
import { Badge, Button, Page, Loading, Empty, ErrorBox, Card } from "../components/ui";
import { useAsync } from "../lib/hooks";
import type { Project, Projects } from "../lib/cases";
import { fmtDate, fmtDateTime, fmtInt, fmt } from "../lib/format";
import { url, download } from "../lib/solutions";
import { route } from "../lib/municipal";
import {
  stages,
  colors,
  priorities,
  origins,
  verbs,
  moves,
  fromParams,
  planPath,
  type Row,
  type Board,
  type Detail,
  type Evidence,
  type Stage,
} from "../lib/plans";
import { money, path as researchPath } from "../lib/research";
import "./studio.css";
import "./plans.css";

const errorText = (e: unknown) =>
  e instanceof ApiError && e.message.startsWith("[")
    ? "Confira os campos, as datas e a referência da ação."
    : String(e);
const plusWeek = (text: string) =>
  new Date(Date.parse(text + "T00:00:00Z") + 7 * 86400000).toISOString().slice(0, 10);

function Source({ project, entry }: { project: number; entry: Evidence }) {
  if (entry.kind === "study")
    return (
      <div className="delta">
        <Link to={researchPath(project, entry.id)}>
          Memória #{entry.id} · CATMAT {entry.code}
        </Link>
        <div>
          {entry.pack} · {entry.count} compras · mediana de {money(entry.median)}
        </div>
        <div>{entry.note}</div>
        <small>SHA-256 · {entry.digest}</small>
      </div>
    );
  if (entry.kind === "manual")
    return <span className="small muted">Ação manual · visível aos membros do projeto</span>;
  if (entry.kind === "municipality") {
    const r = entry.city;
    return (
      <div className="delta">
        <div className="row spread gap wrap">
          <b>
            {r.name} · {r.uf}
          </b>
          <Link to={route + "?project=" + project + "&uf=" + r.uf + "&cidade=" + r.id}>Abrir no Atlas</Link>
        </div>
        <div>
          {fmtInt(r.population)} habitantes estimados · {r.hospitals} hospitais gerais e especializados ·{" "}
          {r.basic} centros de saúde e UBS
        </div>
        <div>
          UBS por 10 mil hab. · {fmt(r.basic10k, 3)} no município e {fmt(entry.region.basic10k, 3)} na região
          de {r.regionName}
        </div>
        <small>
          {entry.edition} · Código {r.id}
        </small>
      </div>
    );
  }
  if (entry.kind === "twin")
    return (
      <div className="delta">
        <Link to={url(project, entry.sector, entry.id)}>
          {entry.name} · v{entry.version}
        </Link>
        <div>
          Demanda {fmtInt(entry.demand)} · capacidade efetiva {fmtInt(entry.active ? entry.capacity : 0)} ·{" "}
          {entry.active ? "ativa" : "pausada"}
        </div>
        <small>Posição de {fmtDateTime(entry.updated)}</small>
      </div>
    );
  return (
    <div className="delta">
      <div className="row spread gap wrap">
        <strong>
          {entry.name} · v{entry.first} → v{entry.last}
        </strong>
        <Link
          to={
            "/nucleo/monitores?project=" +
            project +
            "&monitor=" +
            entry.monitor +
            "&revisao=" +
            entry.revision
          }
        >
          Abrir monitor
        </Link>
      </div>
      <span>{entry.record}</span>
      {[entry.before, entry.after].map((value, index) => (
        <div key={index} className="stack">
          <small>
            {index ? "Depois" : "Antes"} · {fmtDateTime(index ? entry.end : entry.start)}
          </small>
          {value ? (
            <>
              <b>{value.title}</b>
              <span>
                {[value.value != null ? fmt(value.value, 6) : null, value.city, value.status, value.source]
                  .filter(Boolean)
                  .join(" · ")}
              </span>
              {value.url && /^https?:\/\//i.test(value.url) && (
                <a href={value.url} target="_blank" rel="noreferrer">
                  Ver na fonte
                </a>
              )}
            </>
          ) : (
            <span>Ausente no recorte</span>
          )}
        </div>
      ))}
    </div>
  );
}

function Schedule({ board, item, username }: { board: Board; item?: Row; username: string }) {
  return (
    <div className="plan-schedule">
      <label>
        Responsável
        <select name="assignee" defaultValue={item?.assignee || username}>
          {Array.from(new Set([...board.people, ...(item ? [item.assignee] : [])])).map((name) => (
            <option key={name}>{name}</option>
          ))}
        </select>
      </label>
      <label>
        Prioridade
        <select name="priority" defaultValue={item?.priority || "normal"}>
          {Object.entries(priorities).map(([k, title]) => (
            <option key={k} value={k}>
              {title}
            </option>
          ))}
        </select>
      </label>
      <label>
        Prazo
        <input
          type="date"
          required
          name="due"
          min={item?.late ? item.due : board.today}
          defaultValue={item?.due ?? plusWeek(board.today)}
        />
      </label>
    </div>
  );
}
interface PanelProps {
  project: Project;
  board: Board;
  username: string;
  path: string;
  refresh: () => void;
}
function NewPlan({ project, board, username, path, refresh }: PanelProps) {
  const [params, setParams] = useSearchParams();
  const source = fromParams(params);
  const preview = useAsync(
    () => api.post<Evidence>(path + "/preview", source),
    [path, JSON.stringify(source)],
  );
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState("");
  const info = preview.data;
  async function publish(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setFailure("");
    setBusy(true);
    try {
      const data = Object.fromEntries(new FormData(e.currentTarget));
      const saved = await api.post<Detail>(path, { ...data, source });
      setParams({ project: String(project.id), item: String(saved.id) });
      refresh();
    } catch (e) {
      setFailure(errorText(e));
    } finally {
      setBusy(false);
    }
  }
  const proposal =
    info?.kind === "municipality"
      ? "Revisar a rede de saúde de " + info.city.name
      : info?.kind === "monitor"
        ? "Conferir alteração em " + info.name
        : info?.kind === "twin"
          ? "Revisar capacidade de " + info.name
          : info?.kind === "study"
            ? "Revisar pesquisa de preços · CATMAT " + info.code
            : "";
  return (
    <Card title="Nova ação" extra={<Link to={planPath(project.id)}>Cancelar</Link>}>
      <ErrorBox error={preview.error || failure} />
      {preview.loading ? (
        <Loading />
      ) : (
        info && (
          <form className="stack studio-form" onSubmit={publish}>
            <Source project={project.id} entry={info} />
            <label>
              Título da ação
              <input
                name="title"
                required
                minLength={3}
                maxLength={140}
                defaultValue={proposal.slice(0, 140)}
              />
            </label>
            <Schedule board={board} username={username} />
            <label>
              Resultado esperado
              <textarea
                name="note"
                required
                rows={3}
                maxLength={800}
                placeholder="O que verificar e como saber que o trabalho deu certo?"
              />
            </label>
            <span className="small muted">
              A equipe verá a referência e as decisões. Use apenas dados públicos ou agregados. Prazo no
              horário de Brasília.
            </span>
            <Button variant="primary" type="submit" disabled={busy}>
              Registrar ação
            </Button>
          </form>
        )
      )}
    </Card>
  );
}

function Record({ item, project, board, username, path, refresh }: PanelProps & { item: Detail }) {
  const [editing, setEditing] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState("");
  async function change(action: string, extra: object = {}) {
    setBusy(true);
    setError("");
    try {
      await api.post(path + "/" + item.id, { action, note, version: item.version, ...extra });
      refresh();
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(false);
    }
  }
  const blocked = busy || !note.trim();
  return (
    <Card
      title={"#" + item.id + " · " + item.title}
      extra={<Badge color={colors[item.state]}>{stages[item.state]}</Badge>}
    >
      <div className="stack">
        <div className="row gap wrap small">
          <b>{item.assignee}</b>
          <span>{priorities[item.priority]}</span>
          <span className={item.late ? "plan-late" : "muted"}>Prazo {fmtDate(item.due)}</span>
          <Button
            small
            onClick={() =>
              download(
                "acao-" + item.id + "-v" + item.version + ".json",
                JSON.stringify({ format: "mirante.acao/v1", project: project.id, item }, null, 2),
              )
            }
          >
            <Download size={13} />
            Exportar histórico
          </Button>
        </div>
        <p className="excerpt">{item.history[0].note}</p>
        <Source project={project.id} entry={item.source} />
        {project.can_edit && (
          <div className="stack">
            <ErrorBox error={error} />
            <label>
              {item.state === "review" ? "Resultado da revisão ou comentário" : "Justificativa ou comentário"}
              <textarea
                maxLength={800}
                rows={2}
                value={note}
                onChange={(e) => setNote(e.target.value)}
                placeholder="Descreva o que foi feito ou o motivo da mudança."
              />
            </label>
            {item.state === "review" && AUTH_ENABLED && (
              <span className="small muted">
                A conclusão precisa ser registrada por outro analista autorizado.
              </span>
            )}
            {editing ? (
              <form
                className="stack studio-form"
                onSubmit={(e) => {
                  e.preventDefault();
                  void change("schedule", { schedule: Object.fromEntries(new FormData(e.currentTarget)) });
                }}
              >
                <Schedule board={board} username={username} item={item} />
                <div className="row gap wrap">
                  <Button variant="primary" type="submit" disabled={blocked}>
                    Salvar planejamento
                  </Button>
                  <Button onClick={() => setEditing(false)}>Cancelar</Button>
                </div>
              </form>
            ) : (
              <div className="row gap wrap">
                {Object.entries(moves[item.state]).map(([state, text]) => (
                  <Button
                    key={state}
                    variant={text === "Devolver" ? "default" : "primary"}
                    disabled={blocked}
                    onClick={() => change("move", { state })}
                  >
                    {text}
                  </Button>
                ))}
                <Button disabled={blocked} onClick={() => change("comment")}>
                  Comentar
                </Button>
                {item.state !== "done" && (
                  <Button disabled={busy} onClick={() => setEditing(true)}>
                    Replanejar
                  </Button>
                )}
              </div>
            )}
          </div>
        )}
        <div className="row gap spread wrap">
          <h3>Histórico · v{item.version}</h3>
          <Button small onClick={refresh} disabled={busy}>
            <RefreshCw size={13} />
            Atualizar ficha
          </Button>
        </div>
        <ol className="plan-history">
          {[...item.history].reverse().map((h, i) => (
            <li key={i}>
              <p>
                <b>{h.actor}</b> · {verbs[h.action]} · {fmtDateTime(h.at)}
              </p>
              <span className="small muted">
                {stages[h.state]} · {priorities[h.priority]} · {h.assignee} · {fmtDate(h.due)}
              </span>
              <p className="excerpt">{h.note}</p>
            </li>
          ))}
        </ol>
      </div>
    </Card>
  );
}

function File(props: PanelProps & { id: number }) {
  const { path, id, board } = props;
  const { data, loading, error, reload } = useAsync(() => api.get<Detail>(path + "/" + id), [path, id]);
  const newer = board.items.some((i) => i.id === id && i.version !== data?.version);
  if (error) return <ErrorBox error={error} />;
  if (!data) return <Loading />;
  return (
    <div className="stack">
      {newer && (
        <div className="delta">
          Há uma versão mais recente. Atualize a ficha para revisar as mudanças antes de salvar.
        </div>
      )}
      {loading && <Loading />}
      <Record
        key={id + "-" + data.version}
        {...props}
        item={data}
        refresh={() => {
          void reload();
          props.refresh();
        }}
      />
    </div>
  );
}

interface Period {
  start: string;
  end: string;
  created: number;
  completed: number;
  on_time: number;
  linked: number;
  median_hours: number | null;
}
function Results({ path }: { path: string }) {
  const { data, error, loading, reload } = useAsync(
    () => api.get<{ format: string; timezone: string; periods: Period[] }>(path + "/results"),
    [path],
  );
  return (
    <div className="stack">
      <ErrorBox error={error} />
      {loading && <Loading />}
      {data && !error && (
        <>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Período</th>
                  <th>Criadas</th>
                  <th>Concluídas</th>
                  <th>No prazo</th>
                  <th>Com referência</th>
                  <th>Tempo mediano</th>
                </tr>
              </thead>
              <tbody>
                {data.periods.map((row) => (
                  <tr key={row.start}>
                    <td>
                      {fmtDate(row.start)} a {fmtDate(row.end)}
                    </td>
                    <td>{row.created}</td>
                    <td>{row.completed}</td>
                    <td>{row.on_time}</td>
                    <td>{row.linked}</td>
                    <td>
                      {row.median_hours === null
                        ? "—"
                        : row.median_hours < 0.01
                          ? "< 0,01 h"
                          : fmt(row.median_hours) + " h"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="small muted">
            O período atual inclui hoje. As conclusões usam a última data de encerramento das ações ainda
            concluídas. O tempo vai da criação à conclusão. O prazo e a referência são avaliados nas
            concluídas. O relatório não inclui responsáveis ou textos.
          </p>
          <div className="row gap wrap">
            <Button small onClick={reload}>
              Atualizar resultados
            </Button>
            <Button
              small
              onClick={() =>
                download("resultados-" + data.periods[0].end + ".json", JSON.stringify(data, null, 2))
              }
            >
              Baixar indicadores
            </Button>
          </div>
        </>
      )}
    </div>
  );
}

function Queue({ project, username }: { project: Project; username: string }) {
  const [params, setParams] = useSearchParams();
  const path = "/projects/" + project.id + "/plans";
  const draft = fromParams(params);
  const selected = Number(params.get("item"));
  const [state, setState] = useState("active");
  const [priority, setPriority] = useState("");
  const [kind, setKind] = useState("");
  const [mine, setMine] = useState(false);
  const [report, setReport] = useState(false);
  const [offset, setOffset] = useState(0);
  const { data, error, loading, reload } = useAsync(
    () =>
      api.get<Board>(path, { state, mine, priority: priority || undefined, kind: kind || undefined, offset }),
    [path, state, mine, priority, kind, offset],
    25000,
  );
  if (error)
    return (
      <>
        <ErrorBox error={error} />
        <Button onClick={reload}>Tentar novamente</Button>
      </>
    );
  if (!data) return <Loading />;
  const panel = { board: data, path, username, project, refresh: reload };
  const filter = (k: string) => {
    setState(k);
    setOffset(0);
  };
  return (
    <div className="studio stack plans">
      <div className="plan-stages">
        {(Object.keys(stages) as Stage[]).map((k) => (
          <button
            key={k}
            className="stat"
            style={{ borderTopColor: colors[k] }}
            aria-pressed={state === k}
            onClick={() => filter(state === k ? "active" : k)}
          >
            <span className="stat-label">{stages[k]}</span>
            <strong className="stat-value">{data.counts[k]}</strong>
          </button>
        ))}
        <button
          className="stat"
          style={{ borderTopColor: "#ec837b" }}
          aria-pressed={state === "late"}
          onClick={() => filter(state === "late" ? "active" : "late")}
        >
          <span className="stat-label">Em atraso</span>
          <strong className="stat-value">{data.counts.late}</strong>
        </button>
      </div>
      <div className="small muted">
        Totais do projeto · Prazos no horário de Brasília · A lista é atualizada a cada 25 s
      </div>
      <details className="delta" onToggle={(e) => setReport(e.currentTarget.open)}>
        <summary>Resultados do projeto · últimos 30 dias</summary>
        {report && <Results path={path} />}
      </details>
      <div className="plan-workspace">
        <div className="stack">
          <Card
            title="Fila de trabalho"
            extra={
              project.can_edit && (
                <Link className="btn btn-primary btn-sm" to={planPath(project.id) + "&nova=1"}>
                  <Plus size={14} />
                  Nova ação
                </Link>
              )
            }
          >
            <div className="stack">
              <div className="plan-filters">
                <select aria-label="Etapa" value={state} onChange={(e) => filter(e.target.value)}>
                  {Object.entries({
                    active: "Em aberto",
                    ...stages,
                    late: "Em atraso",
                    all: "Todas as etapas",
                  }).map(([key, title]) => (
                    <option key={key} value={key}>
                      {title}
                    </option>
                  ))}
                </select>
                <select
                  aria-label="Origem"
                  value={kind}
                  onChange={(e) => {
                    setKind(e.target.value);
                    setOffset(0);
                  }}
                >
                  <option value="">Todas as origens</option>
                  {Object.entries(origins).map(([key, title]) => (
                    <option key={key} value={key}>
                      {title}
                    </option>
                  ))}
                </select>
                <select
                  aria-label="Filtrar prioridade"
                  value={priority}
                  onChange={(e) => {
                    setPriority(e.target.value);
                    setOffset(0);
                  }}
                >
                  <option value="">Todas as prioridades</option>
                  {Object.entries(priorities).map(([key, title]) => (
                    <option key={key} value={key}>
                      {title}
                    </option>
                  ))}
                </select>
                <label className="inline">
                  <input
                    type="checkbox"
                    checked={mine}
                    onChange={(e) => {
                      setMine(e.target.checked);
                      setOffset(0);
                    }}
                  />
                  Só as minhas
                </label>
              </div>
              <div className="stack plan-list">
                {data.items.map((r) => (
                  <button
                    key={r.id}
                    aria-pressed={selected === r.id && !draft}
                    onClick={() => setParams({ project: String(project.id), item: String(r.id) })}
                  >
                    <div className="row gap-sm wrap">
                      <Badge color={colors[r.state]}>{stages[r.state]}</Badge>
                      <span className="small muted">{origins[r.kind]}</span>
                      {r.priority !== "normal" && (
                        <span className="small plan-late">{priorities[r.priority]}</span>
                      )}
                    </div>
                    <b>
                      #{r.id} · {r.title}
                    </b>
                    <span className={"small row gap-sm wrap " + (r.late ? "plan-late" : "muted")}>
                      <CalendarClock size={13} />
                      {fmtDate(r.due)} · {r.assignee}
                    </span>
                  </button>
                ))}
              </div>
              {!data.items.length && (loading ? <Loading /> : <Empty>Nenhuma ação nesta seleção.</Empty>)}
              <div className="row gap spread wrap">
                {!!offset && (
                  <Button small onClick={() => setOffset(offset - 30)}>
                    Anterior
                  </Button>
                )}
                {data.more && (
                  <Button small onClick={() => setOffset(offset + 30)}>
                    Próxima
                  </Button>
                )}
              </div>
            </div>
          </Card>
        </div>
        <div className="stack plan-detail">
          {draft && project.can_edit ? (
            <NewPlan {...panel} key={params.toString()} />
          ) : selected ? (
            <File {...panel} key={selected} id={selected} />
          ) : (
            <Card title="Da evidência à decisão">
              <div className="stack">
                <p>Selecione uma ação ou abra uma referência para criar a primeira tarefa da equipe.</p>
                <Link to={"/atlas/municipios?project=" + project.id}>Comparar municípios no Atlas</Link>
                <Link to={"/nucleo/monitores?project=" + project.id}>Revisar mudanças em monitores</Link>
                <Link to={url(project.id)}>Conferir capacidade nas soluções setoriais</Link>
              </div>
            </Card>
          )}
        </div>
      </div>
    </div>
  );
}
export default function Plans() {
  const [params, setParams] = useSearchParams();
  const projects = useAsync(() => api.get<Projects>("/projects"));
  const list = projects.data?.projects ?? [];
  const project = params.has("project") ? list.find((p) => p.id === Number(params.get("project"))) : list[0];
  return (
    <Page
      title="Plano de ação"
      subtitle="Atribua responsabilidades, acompanhe prazos e registre o resultado da revisão."
      actions={
        <>
          {project && <Link to={"/nucleo/operacoes?project=" + project.id}>Centro de operações</Link>}
          <select
            aria-label="Projeto"
            value={project?.id ?? ""}
            onChange={(e) => setParams({ project: e.target.value })}
          >
            {!project && <option value="">Escolha um projeto</option>}
            {list.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </select>
        </>
      }
    >
      {projects.error ? (
        <ErrorBox error={projects.error} />
      ) : projects.loading ? (
        <Loading />
      ) : project ? (
        <Queue key={project.id} project={project} username={projects.data!.username} />
      ) : (
        <Empty>Escolha um projeto disponível.</Empty>
      )}
    </Page>
  );
}
