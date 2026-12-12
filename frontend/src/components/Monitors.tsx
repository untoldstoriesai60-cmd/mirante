import { useState, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { BellPlus, RefreshCw } from "lucide-react";
import { changesPath } from "../lib/plans";
import { api } from "../lib/api";
import type { Project } from "../lib/cases";
import { useAsync } from "../lib/hooks";
import { EVENT_LABELS, fmtDateTime, fmtInt } from "../lib/format";
import {
  differences,
  link,
  root,
  status,
  type Comparison,
  type Entry,
  type Facility,
  type Monitor,
  type Revision,
} from "../lib/studio";
import type { SeriesInfo } from "../lib/operations";
import { Badge, Button, Card, Empty, ErrorBox, Loading } from "./ui";
import SeriesEntity from "./SeriesEntity";
import { useStates } from "./Facilities";

function Create({ id, done }: { id: number; done: (monitor?: number) => void }) {
  const [params] = useSearchParams();
  const [mode, setMode] = useState(params.get("indicator") ? "series" : "events");
  const [days, setDays] = useState(params.get("days") || "");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [indicator, setIndicator] = useState(params.get("indicator") ?? "");
  const [entity, setEntity] = useState(params.get("entity") || "pais:BR");
  const indicators = useAsync(() => api.get<SeriesInfo[]>("/analytics/indicators"));
  const facilities = useAsync(() => api.get<Facility[]>(root(id) + "/facilities"));
  const states = useStates();
  async function save(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = Object.fromEntries(new FormData(e.currentTarget)) as Record<string, string>;
    const { name, minimum, facility, term, ...filters } = form;
    const rule =
      mode === "series"
        ? { indicator, entity, minimum }
        : {
            minimum,
            term,
            facility: facility || null,
            scope: Object.fromEntries(Object.entries(filters).filter(([, v]) => !!v)),
          };
    setBusy(true);
    setError("");
    try {
      const data = await api.post<Monitor>(root(id) + "/watches", { name, rule });
      done(data.id);
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <Card title="Criar monitor do projeto">
      <form className="stack studio-form" onSubmit={save}>
        <div className="grid g3">
          <label>
            Nome do monitor
            <input name="name" maxLength={100} required placeholder="Ex. Manutenção no Pará" />
          </label>
          <label>
            Monitorar
            <select value={mode} onChange={(e) => setMode(e.target.value)}>
              <option value="events">Eventos e território</option>
              <option value="series">Série de indicador</option>
            </select>
          </label>
          <label>
            Mínimo de mudanças por alerta
            <input name="minimum" required type="number" min="1" max="10000" defaultValue="1" />
          </label>
          {mode === "series" ? (
            <>
              <label>
                Indicador monitorado
                <select
                  required
                  value={indicator}
                  onChange={(e) => {
                    setIndicator(e.target.value);
                    setEntity("pais:BR");
                  }}
                >
                  <option value="">Selecione uma série</option>
                  {indicators.data?.map((i) => (
                    <option key={i.key} value={i.key}>
                      {i.label}
                    </option>
                  ))}
                </select>
              </label>
              <SeriesEntity indicators={[indicator]} entity={entity} change={setEntity} />
            </>
          ) : (
            <>
              <label>
                Tipo de evento
                <select name="kind" defaultValue={params.get("kind") ?? ""}>
                  <option value="">Todos os tipos</option>
                  {Object.entries(EVENT_LABELS).map(([k, v]) => (
                    <option key={k} value={k}>
                      {v}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                UF de associação
                <select key={String(!!states.data)} name="uf" defaultValue={params.get("uf") ?? ""}>
                  <option value="">Todas as UFs</option>
                  {Object.entries(states.data?.states ?? {}).map(([k, v]) => (
                    <option key={k} value={k}>
                      {k} · {v}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Palavras no título
                <input name="term" maxLength={100} placeholder="Ex. manutenção" />
              </label>
              <label>
                Período UTC
                <select name="days" value={days} onChange={(e) => setDays(e.target.value)}>
                  <option value="">Livre ou datas fixas</option>
                  {[7, 30, 90].map((n) => (
                    <option key={n} value={n}>
                      Últimos {n} dias
                    </option>
                  ))}
                </select>
              </label>
              {!days && (
                <>
                  <label>
                    De
                    <input name="start" type="date" defaultValue={params.get("start") ?? ""} />
                  </label>
                  <label>
                    Até
                    <input name="end" type="date" defaultValue={params.get("end") ?? ""} />
                  </label>
                </>
              )}
              <label>
                Raio de um cadastro
                <select
                  name="facility"
                  key={String(!!facilities.data)}
                  defaultValue={params.get("facility") ?? ""}
                >
                  <option value="">Sem filtro de distância</option>
                  {facilities.data?.map((f) => (
                    <option key={f.id} value={f.id}>
                      {f.name} · {f.radius} km
                    </option>
                  ))}
                </select>
              </label>
            </>
          )}
        </div>
        <span className="small muted">
          O primeiro resultado vira referência. Alterações seguintes geram histórico. O raio considera apenas
          eventos com coordenadas. Datas de pregões correspondem à publicação. O monitor fica visível para todo o
          projeto.
        </span>
        <ErrorBox error={error || states.error || indicators.error || facilities.error} />
        <div className="row gap wrap">
          <Button variant="primary" disabled={busy || !!facilities.loading || !!states.loading} type="submit">
            Iniciar monitor
          </Button>
          <Button disabled={busy} onClick={() => done()}>
            Cancelar
          </Button>
        </div>
      </form>
    </Card>
  );
}

function Facts({ entry }: { entry: Entry }) {
  return (
    <div className="stack">
      <strong>{entry.title}</strong>
      <span className="small muted">
        {[
          entry.source,
          entry.city,
          entry.at && fmtDateTime(entry.at),
          entry.status,
          entry.deadline && "Prazo " + fmtDateTime(entry.deadline),
          entry.value != null &&
            entry.value.toLocaleString(
              "pt-BR",
              entry.source === "PNCP" ? { style: "currency", currency: "BRL" } : { maximumFractionDigits: 8 },
            ),
          entry.lat != null && entry.lon != null && entry.lat + ", " + entry.lon,
          entry.distance != null && entry.distance + " km",
        ]
          .filter(Boolean)
          .join(" · ")}
      </span>
      {entry.url && /^https?:\/\//i.test(entry.url) && (
        <a href={entry.url} target="_blank" rel="noreferrer">
          Consultar fonte
        </a>
      )}
    </div>
  );
}

function Review({ project, rev, reload }: { project: Project; rev: Revision; reload: () => void }) {
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function submit(status: string) {
    setBusy(true);
    try {
      await api.post(root(project.id) + `/revisions/${rev.id}/review`, { status, note, version: rev.version });
      reload();
      setNote("");
      setError("");
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      {rev.history.map((h, i) => (
        <div className="small" key={i}>
          {fmtDateTime(h.at)} · {h.by} · {status[h.status]} — {h.note}
        </div>
      ))}
      {project.can_edit && ["open", "seen"].includes(rev.status) && (
        <div className="stack">
          <label>
            Justificativa do alerta
            <input value={note} onChange={(e) => setNote(e.target.value)} maxLength={500} />
          </label>
          <div className="row gap wrap">
            {rev.status === "open" && (
              <Button small disabled={busy || !note.trim()} onClick={() => submit("seen")}>
                Iniciar análise
              </Button>
            )}
            <Button small variant="primary" disabled={busy || !note.trim()} onClick={() => submit("closed")}>
              Encerrar alerta
            </Button>
          </div>
          <ErrorBox error={error} />
        </div>
      )}
    </>
  );
}

function Detail({
  project,
  rev,
  versions,
  reload,
}: {
  project: Project;
  rev: Revision;
  versions: Revision[];
  reload: () => void;
}) {
  const [previous, setPrevious] = useState("");

  return (
    <div className="stack review-detail">
      <Review project={project} rev={rev} reload={reload} />
      {rev.sequence > 1 && (
        <label>
          Comparar com
          <select
            value={previous}
            onChange={(e) => {
              setPrevious(e.target.value);
            }}
          >
            <option value="">Versão imediatamente anterior</option>
            {versions
              .filter((v) => v.watch_id === rev.watch_id && v.sequence < rev.sequence - 1)
              .map((v) => (
                <option key={v.id} value={v.id}>
                  Versão {v.sequence} · {fmtDateTime(v.at)}
                </option>
              ))}
          </select>
        </label>
      )}
      {rev.area && (
        <span>
          {rev.area.name} · Raio de {rev.area.radius} km · {rev.area.lat}, {rev.area.lon}
        </span>
      )}
      <Diff project={project} key={previous} url={root(project.id) + "/revisions/" + rev.id} filters={{ previous }} />
    </div>
  );
}

function Diff({ url, filters, project }: { url: string; filters: Record<string, string>; project: Project }) {
  const [offset, setOffset] = useState(0);
  const rows = useAsync(
    () => api.get<Comparison>(url, { ...filters, offset }),
    [url, JSON.stringify(filters), offset],
  );
  const data = rows.data;
  return (
    <>
      <ErrorBox error={rows.error} />
      {rows.loading && <Loading />}
      {data && (
        <>
          <span className="small muted">
            {data.previous
              ? `V${data.previous.sequence} (${fmtDateTime(data.previous.at)}) → V${data.revision.sequence} (${fmtDateTime(data.revision.at)})`
              : "Referência inicial"}{" "}
            · {fmtInt(data.total)} registros na comparação
          </span>
          {data.items.map((row) => (
            <div className="delta" key={row.key}>
              <div className="row gap wrap small">
                <Badge>{differences[row.kind]}</Badge>
                {row.key}
                {project.can_edit && data.previous && <Link to={changesPath(project.id, data.revision.id, data.previous.id, row.key)}>Criar ação</Link>}
              </div>
              <div className={row.before && row.after ? "grid g2" : ""}>
                {row.before && (
                  <div>
                    <small>Antes</small>
                    <Facts entry={row.before} />
                  </div>
                )}
                {row.after && (
                  <div>
                    <small>Nesta versão</small>
                    <Facts entry={row.after} />
                  </div>
                )}
              </div>
            </div>
          ))}
          {data.total > 30 && (
            <div className="row gap">
              <Button small disabled={!offset} onClick={() => setOffset(offset - 30)}>
                Anteriores
              </Button>
              <Button small disabled={offset + 30 >= data.total} onClick={() => setOffset(offset + 30)}>
                Próximos
              </Button>
            </div>
          )}
        </>
      )}
    </>
  );
}

function TimeRange({ url, project }: { url: string; project: Project }) {
  const [filters, setFilters] = useState<{ start: string; end: string }>();
  return (
    <details className="review-detail">
      <summary>Comparar por data e hora</summary>
      <div className="stack">
        <p className="small muted">
          Use a hora local deste navegador. Cada lado usa a última versão registrada até o instante escolhido.
          Períodos sem coleta ou com o monitor pausado podem ter lacunas.
        </p>
        <form
          className="row wrap gap studio-form"
          onChange={() => setFilters(undefined)}
          onSubmit={(event) => {
            event.preventDefault();
            const form = new FormData(event.currentTarget);
            const instant = (field: string) => new Date(String(form.get(field))).toISOString();
            setFilters({ start: instant("start"), end: instant("end") });
          }}
        >
          <label>
            Primeiro instante
            <input type="datetime-local" required name="start" step="1" />
          </label>
          <label>
            Segundo instante
            <input type="datetime-local" required name="end" step="1" />
          </label>
          <Button type="submit" small>
            Comparar período
          </Button>
        </form>
        {filters && <Diff project={project} key={JSON.stringify(filters)} url={url} filters={filters} />}
      </div>
    </details>
  );
}

export function Monitors({ project, compact = false }: { project: Project; compact?: boolean }) {
  const [params, setParams] = useSearchParams();
  const url = root(project.id);
  const [selected, setSelected] = useState(compact ? "" : params.get("monitor") || "");
  const [pending, setPending] = useState(compact);
  const [opened, setOpened] = useState(compact ? 0 : Number(params.get("revisao")) || 0);
  const [cursor, setCursor] = useState<number[]>([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const watches = useAsync(() => api.get<Monitor[]>(url + "/watches"), [url], 30000);
  const revisions = useAsync(
    () => api.get<Revision[]>(url + "/revisions", { watch_id: selected, pending, before: cursor.at(-1) }),
    [url, selected, pending, cursor.at(-1)],
    30000,
  );
  const list = watches.data ?? [];
  const page = revisions.data ?? [];
  function reload() {
    watches.reload();
    revisions.reload();
  }
  function filter(id: string, only: boolean) {
    setSelected(id);
    setPending(only);
    setOpened(0);
    setCursor([]);
  }
  function close(id?: number) {
    setParams({ project: String(project.id) });
    if (id) {
      filter(String(id), false);
      reload();
    }
  }
  async function change(m: Monitor, action: string) {
    setError("");
    setBusy(true);
    try {
      await api.post(url + `/watches/${m.id}/${action}`);
      reload();
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="stack">
      {!compact && (
        <div className="row gap spread wrap">
          <span className="muted small">
            Confere dados locais após as coletas e a cada 5 minutos com o worker ativo. Configure as coletas no
            Catálogo de dados ou Node-RED.
          </span>
          {project.can_edit && !params.has("new") && (
            <Link className="btn btn-primary" to={link(project.id, "&new=1")}>
              <BellPlus size={15} />
              Novo monitor
            </Link>
          )}
        </div>
      )}
      {!compact && project.can_edit && params.has("new") && <Create id={project.id} done={close} />}
      <ErrorBox error={error || watches.error || revisions.error} />
      <div className={compact ? "stack" : "studio-grid"}>
        {!compact && (
          <Card
            title="Consultas monitoradas"
            extra={<Badge>{list.filter((m) => m.active).length} em operação</Badge>}
          >
            {!list.length && (
              <Empty>Crie um monitor aqui ou a partir da linha do tempo, da linhagem e dos cadastros.</Empty>
            )}
            {list.map((m) => {
              const r = m.rule,
                s = r.scope;
              const scope = r.indicator
                ? [r.indicator, r.entity]
                : [
                    s?.uf,
                    EVENT_LABELS[s?.kind ?? ""] ?? "Eventos",
                    r.term,
                    s?.days && `${s.days} dias`,
                    s?.start,
                    s?.end,
                    r.facility && `Área #${r.facility}`,
                  ];
              return (
                <div key={m.id} className="watch-item stack">
                  <div className="row gap spread wrap">
                    <strong>{m.name}</strong>
                    <Badge color={m.active ? "#55dcb8" : "#bbb"}>{m.active ? "Ativo" : "Pausado"}</Badge>
                  </div>
                  <span>{scope.filter(Boolean).join(" · ")}</span>
                  <span className="muted small">
                    Mínimo de mudanças · {r.minimum}
                    <br />
                    Verificado em {fmtDateTime(m.checked_at)}
                  </span>
                  <ErrorBox error={m.error} />
                  <div className="row gap wrap">
                    <Button small onClick={() => filter(String(m.id), false)}>
                      Histórico
                    </Button>
                    {project.can_edit && (
                      <>
                        {m.active && (
                          <Button small disabled={busy} onClick={() => change(m, "check")}>
                            Verificar
                          </Button>
                        )}
                        <Button small disabled={busy} onClick={() => change(m, m.active ? "pause" : "resume")}>
                          {m.active ? "Pausar" : "Retomar"}
                        </Button>
                      </>
                    )}
                  </div>
                </div>
              );
            })}
          </Card>
        )}
        <div className="stack">
          <div className="row wrap gap">
            <select
              aria-label="Filtrar monitor"
              value={selected}
              onChange={(e) => filter(e.target.value, pending)}
            >
              <option value="">Todos os monitores</option>
              {list.map((m) => (
                <option key={m.id} value={m.id}>
                  {m.name}
                </option>
              ))}
            </select>
            <label className="inline">
              <input type="checkbox" checked={pending} onChange={(e) => filter(selected, e.target.checked)} />
              Apenas pendentes
            </label>
            <Button small disabled={revisions.loading} onClick={reload}>
              <RefreshCw size={14} />
              Atualizar fila
            </Button>
          </div>
          {!compact && (
            <span className="small muted">
              Prioridade média a partir de 2× o mínimo e alta a partir de 5×. Saídas também podem ocorrer quando
              uma janela móvel avança.
            </span>
          )}
          {!compact && selected && <TimeRange project={project} key={selected} url={url + "/watches/" + selected + "/compare"} />}
          {!page.length && (revisions.loading ? <Loading /> : <Empty>Nenhuma revisão nesta seleção.</Empty>)}
          {page.map((v) => (
            <Card
              key={v.id}
              title={list.find((m) => m.id === v.watch_id)?.name || `Monitor #${v.watch_id}`}
              extra={
                <Badge color={v.status === "open" ? "#f4b65c" : undefined}>
                  {status[v.status]}
                  {v.priority && " · " + v.priority}
                </Badge>
              }
            >
              <div className="stack">
                <div className="small muted">
                  Versão {v.sequence} · {fmtDateTime(v.at)} · {fmtInt(v.total)} registros
                </div>
                <div className="row wrap spread gap">
                  <span className="revision-tally">
                    {v.sequence === 1
                      ? "Referência inicial"
                      : `+${v.added} entradas · −${v.removed} saídas · ${v.changed} alterações`}
                  </span>
                  <Button small onClick={() => setOpened(opened === v.id ? 0 : v.id)}>
                    {opened === v.id ? "Recolher" : v.sequence === 1 ? "Ver referência" : "Comparar versões"}
                  </Button>
                </div>
                {opened === v.id && <Detail project={project} rev={v} versions={page} reload={reload} />}
              </div>
            </Card>
          ))}
          <div className="row gap">
            {!!cursor.length && (
              <Button small onClick={() => setCursor(cursor.slice(0, -1))}>
                Mais recentes
              </Button>
            )}
            {page.length === 50 && (
              <Button small onClick={() => setCursor([...cursor, page.at(-1)!.id])}>
                Mais antigas
              </Button>
            )}
          </div>
          {compact && <Link to={link(project.id)}>Gerenciar monitores</Link>}
        </div>
      </div>
    </div>
  );
}
