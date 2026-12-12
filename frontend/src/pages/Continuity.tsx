import { useRef, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { Activity, FileCheck, Network, ChevronRight, Radio, Download, ClipboardCheck } from "lucide-react";
import { api } from "../lib/api";
import { useAsync } from "../lib/hooks";
import { Button, Empty, ErrorBox, Loading, Page } from "../components/ui";
import type { Project, Projects } from "../lib/cases";
import { url, download, type Twin } from "../lib/solutions";
import { fmtDateTime } from "../lib/format";
import {
  rooms,
  path,
  routes,
  titles,
  statuses,
  modeNames,
  verbs,
  errorLabel,
  type View,
  type Index,
  type Desk,
  type Room,
  type Access,
  type Context,
} from "../lib/readiness";
import { Board, Explorer } from "./ReadinessBoard";
import Reports from "./ReadinessReports";
import "./continuity.css";

const links = { board: ["Defesa", "Quadro"], graph: ["Núcleo", "Objetos"], report: ["IA", "Relatórios"] };
const icons = { board: Activity, graph: Network, report: FileCheck };
function Lobby({ view, p }: { view: View; p: Project }) {
  const navigate = useNavigate();
  const [before, change] = useState<number[]>([]);
  const list = useAsync(() => api.get<Index>(rooms(p.id), { before: before.at(-1) }), [before], 7000);
  const twins = useAsync(() =>
    api.get<(Twin & { context: { exercise?: boolean } })[]>("/projects/" + p.id + "/twins"),
  );
  const choices = twins.data?.filter((t) => !t.context.exercise) || [];
  const [mode, pick] = useState("project");
  const [params] = useSearchParams();
  const [changed, check] = useState<number[]>();
  const units = changed ?? choices.filter((t) => t.id === Number(params.get("unidade"))).map((t) => t.id);
  const [title, name] = useState("");
  const [error, fail] = useState("");
  const [saving, save] = useState(false);
  async function start() {
    save(true);
    fail("");
    try {
      const newRoom = await api.post<Room>(rooms(p.id), {
        mode,
        title: title.trim() || list.data?.scenarios[mode] || "Continuidade de serviços",
        units: mode === "project" ? units : [],
      });
      navigate(path(view, p.id, newRoom.id));
    } catch (e) {
      fail(errorLabel(e));
    } finally {
      save(false);
    }
  }
  if (!list.data) return list.error ? <ErrorBox error={list.error} /> : <Loading />;
  return (
    <div className="cr-grid">
      <section className="cr-panel">
        <div className="cr-sub">
          <Radio size={15} /> Salas do projeto
        </div>
        <h2>{p.name}</h2>
        <p>
          As equipes de Defesa, Núcleo e IA acessam as mesmas medições e o mesmo diário. O acesso segue as
          permissões do projeto.
        </p>
        <ErrorBox error={list.error} />
        {list.data.items.map((r) => (
          <Link className="cr-room" key={r.id} to={path(view, p.id, r.id)}>
            <div>
              <small>
                {modeNames[r.mode]} · {statuses[r.status]}
              </small>
              <h3>{r.title}</h3>
              <small>
                #{r.id} · {r.owner} · {fmtDateTime(r.at)}
              </small>
            </div>
            <ChevronRight size={16} />
          </Link>
        ))}
        {!list.data.items.length && <Empty>Nenhuma sala neste projeto.</Empty>}
        <div className="row gap">
          {!!before.length && (
            <Button small onClick={() => change(before.slice(0, -1))}>
              Mais recentes
            </Button>
          )}
          {list.data.more && (
            <Button small onClick={() => change([...before, list.data!.items.at(-1)!.id])}>
              Mais antigas
            </Button>
          )}
        </div>
      </section>
      {p.can_edit ? (
        <section className="cr-panel stack">
          <h2>Abrir sala</h2>
          <div className="cr-modes">
            {Object.entries({ project: "Acompanhar unidades do Núcleo", ...list.data.scenarios }).map(
              ([key, label]) => (
                <button key={key} className="cr-choice" aria-pressed={key === mode} onClick={() => pick(key)}>
                  <small>{key === "project" ? "Dados do projeto" : "Exercício com instrutor"}</small>
                  {label}
                </button>
              ),
            )}
          </div>
          <label>
            Nome da sala
            <input
              placeholder={list.data.scenarios[mode] || "Continuidade de serviços"}
              value={title}
              maxLength={100}
              onChange={(e) => name(e.target.value)}
            />
          </label>
          {mode === "project" ? (
            <>
              <div className="row spread wrap gap">
                <b>Unidades · {units.length}/12</b>
                <Link to={url(p.id)}>Cadastrar no Núcleo</Link>
              </div>
              <ErrorBox error={twins.error} />
              {twins.loading ? (
                <Loading />
              ) : !choices.length ? (
                <p>Cadastre uma unidade do projeto ou escolha um dos exercícios para começar.</p>
              ) : (
                <div className="cr-pick">
                  {choices.map((t) => (
                    <label key={t.id} className="inline">
                      <input
                        type="checkbox"
                        checked={units.includes(t.id)}
                        disabled={units.length >= 12 && !units.includes(t.id)}
                        onChange={(e) =>
                          check(e.target.checked ? [...units, t.id] : units.filter((x) => x !== t.id))
                        }
                      />
                      {t.name} · {t.context.unit} · v{t.version}
                    </label>
                  ))}
                </div>
              )}
              <small>
                Registre uma posição das unidades agora. A coordenação poderá incorporar novas medições sem
                alterar o histórico.
              </small>
            </>
          ) : (
            <p>
              Você será o instrutor. Libere quatro informes ao seu ritmo. A equipe só verá as etapas já
              abertas. Os dados fictícios ficam separados das ações do projeto.
            </p>
          )}
          <ErrorBox error={error} />
          <Button
            variant="primary"
            disabled={
              saving || (mode === "project" && !units.length) || (!!title.trim() && title.trim().length < 3)
            }
            onClick={start}
          >
            {mode === "project" ? "Abrir acompanhamento" : "Iniciar exercício"}
          </Button>
        </section>
      ) : (
        <section className="cr-panel">
          Acesso para leitura. Aguarde a coordenação abrir uma sala neste projeto.
        </section>
      )}
    </div>
  );
}

function Journal({ ctx }: { ctx: Context }) {
  const { events, room, frame, go, active, post, busy } = ctx;
  const reads = events.filter((e) => e.kind === "ack");
  return (
    <section className="cr-panel">
      <div className="row spread gap wrap">
        <h3>Diário do corte · {frame.label}</h3>
        <div className="row wrap gap">
          {reads.length > 0 && <small>Leituras · {reads.map((e) => e.author).join(", ")}</small>}
          {active && !reads.some((e) => e.author === room.me) && (
            <Button small disabled={busy} onClick={() => post("ack")}>
              <ClipboardCheck size={15} />
              Confirmar leitura
            </Button>
          )}
        </div>
      </div>
      <div className="cr-journal">
        {[...events].reverse().map((e) => (
          <div key={e.id}>
            <small>
              #{e.id} · {fmtDateTime(e.at)}
            </small>
            <span>
              <b>{e.author}</b> · {verbs[e.kind]} {e.ref && <Link to={go("board", e.ref)}>{e.ref}</Link>}
              {e.kind === "report" && (
                <Link to={go("report", "e" + e.id)}>
                  #{e.id} · {e.evaluation?.score}%
                </Link>
              )}
              {e.kind === "review" && (
                <Link to={go("report", "e" + e.report)}>
                  #{e.report} · {e.decision === "accepted" ? "Aceito" : "Devolvido"}
                </Link>
              )}
              {e.text && <div>{e.text}</div>}
            </span>
          </div>
        ))}
      </div>
    </section>
  );
}

function Session({ view, project, id }: { view: View; project: number; id: number }) {
  const [params, set] = useSearchParams();
  const [busy, wait] = useState(false);
  const [problem, fail] = useState("");
  const [ending, end] = useState(0);
  const endpoint = rooms(project) + "/" + id;
  const last = useRef<Desk | undefined>(undefined);
  const sync = useAsync(
    async () => {
      const cached = last.current;
      const fresh = await api.get<Desk | ({ unchanged: true } & Access)>(endpoint, {
        known: cached?.version,
      });
      const value = "unchanged" in fresh ? { ...cached!, ...fresh } : fresh;
      if (!last.current || last.current.version <= value.version) last.current = value;
      return last.current;
    },
    [endpoint],
    2500,
  );
  const room = sync.data;
  if (sync.error) return <ErrorBox error={sync.error} />;
  if (!room) return <Loading />;
  const live = room.frames.length;
  const index = params.has("corte") ? Number(params.get("corte")) : live;
  const frame = room.frames[index - 1];
  if (!frame)
    return (
      <Empty>
        Corte indisponível. <Link to={path(view, project, id)}>Voltar ao atual</Link>
      </Empty>
    );
  const events = room.events.filter((e) => e.frame === index);
  const active = room.writable && index === live && room.status === "active";
  const exercise = room.mode !== "project";
  const go = (target: View, object?: string) =>
    path(target, project, id, params.has("corte") ? index : undefined, object);
  async function post(verb: string, payload: object = {}) {
    if (busy) return false;
    wait(true);
    fail("");
    try {
      await api.post(endpoint + "/" + verb, { frame: index, ...payload });
      if (verb === "control") {
        end(0);
        set({ project: String(project), sala: String(id) }, { replace: true });
      }
      return true;
    } catch (e) {
      fail(errorLabel(e));
      return false;
    } finally {
      await sync.reload();
      wait(false);
    }
  }
  const control = (action: string) => post("control", { action, version: room.version });
  const ctx = { room, project, frame, active, busy, post, go, events };
  const selected = params.get("objeto") || "";
  const pinned = params.has("corte");
  return (
    <>
      <section className="cr-head">
        <div className="row wrap spread gap">
          <div>
            <div className="cr-sub">
              {exercise ? "Exercício fictício · " + modeNames[room.mode] : "Dados do projeto"} · #{id} ·{" "}
              {statuses[room.status]}
            </div>
            <h2>{room.title}</h2>
            <small>
              {exercise ? "Instrutor" : "Coordenação"} · {room.owner} &nbsp; / &nbsp; v{room.version} ·
              Atualização a cada 2,5 s
            </small>
          </div>
          <div className="row wrap gap cr-actions">
            <Button
              small
              onClick={() =>
                download(
                  "mirante-sala-" + id + ".json",
                  JSON.stringify(
                    {
                      format: "mirante.continuidade/v1",
                      project,
                      id,
                      title: room.title,
                      mode: room.mode,
                      status: room.status,
                      version: room.version,
                      frames: room.frames,
                      events: room.events,
                      graphs: room.graphs,
                      types: room.types,
                    },
                    null,
                    2,
                  ),
                )
              }
            >
              <Download size={14} />
              Exportar sala
            </Button>
            {room.owner_controls && index === live && room.status !== "closed" && (
              <>
                {room.status === "paused" ? (
                  <Button small disabled={busy} onClick={() => control("resume")}>
                    Retomar
                  </Button>
                ) : (
                  <>
                    <Button small disabled={busy} onClick={() => control("pause")}>
                      Pausar
                    </Button>
                    {live < room.limit && (
                      <Button small variant="primary" disabled={busy} onClick={() => control("advance")}>
                        {exercise ? "Liberar informe" : "Atualizar medições"}
                      </Button>
                    )}
                  </>
                )}
                <Button small onClick={() => end(room.version)}>
                  Encerrar
                </Button>
              </>
            )}
          </div>
        </div>
        {ending === room.version && (
          <div className="cr-alert row wrap gap">
            A sala passará a ser somente leitura, inclusive para relatórios pendentes.
            <Button small disabled={busy} variant="danger" onClick={() => control("close")}>
              Confirmar encerramento
            </Button>
            <Button small onClick={() => end(0)}>
              Cancelar
            </Button>
          </div>
        )}
        <nav className="cr-tabs" aria-label="Sala compartilhada">
          {(Object.keys(routes) as View[]).map((v) => {
            const Icon = icons[v];
            const [area, label] = links[v];
            return (
              <Link
                aria-current={v === view ? "page" : undefined}
                aria-label={area + " · " + label}
                to={go(v, selected || undefined)}
                key={v}
              >
                <Icon size={15} />
                <span>
                  {area}
                  <span className="cr-separator"> · </span>
                  <span className="cr-view">{label}</span>
                </span>
              </Link>
            );
          })}
        </nav>
        <div className="row wrap spread gap">
          <div className="cr-time">
            {room.frames.map((f) => (
              <Link
                aria-current={f.number === index ? "step" : undefined}
                to={path(view, project, id, f.number)}
                key={f.number}
              >
                {f.label}
              </Link>
            ))}
            {exercise && (
              <small>
                {live} de {room.limit} informes
              </small>
            )}
          </div>
          {pinned && <Link to={path(view, project, id)}>Acompanhar o corte atual</Link>}
        </div>
        <div className="cr-inform">
          <b>{frame.label}</b> {frame.message}
        </div>
        {index !== live && (
          <div className="cr-alert">
            Histórico em leitura. O corte atual já é {room.frames.at(-1)?.label}.
          </div>
        )}
        {!room.independent && (
          <small>
            Modo individual · todos usam a conta local. Ative a autenticação para separar autoria e revisão.
          </small>
        )}
      </section>
      <ErrorBox error={problem} />
      <div className="stack" key={index + "-" + view}>
        {view === "board" ? (
          <Board ctx={ctx} selected={selected} />
        ) : view === "graph" ? (
          <Explorer ctx={ctx} selected={selected} />
        ) : (
          <Reports ctx={ctx} selected={selected} />
        )}
        <Journal ctx={ctx} />
      </div>
    </>
  );
}

export default function Continuity({ view }: { view: View }) {
  const projects = useAsync(() => api.get<Projects>("/projects"));
  const [params, set] = useSearchParams();
  const options = projects.data?.projects ?? [];
  const p = params.has("project")
    ? options.find((item) => item.id === Number(params.get("project")))
    : options[0];
  const id = Number(params.get("sala"));
  return (
    <Page
      title={titles[view]}
      subtitle={id ? undefined : "Coordene equipes e acompanhe a capacidade dos serviços por projeto."}
      actions={
        <>
          {id && p ? <Link to={path(view, p.id)}>← Salas de {p.name}</Link> : null}
          <select
            aria-label="Projeto de continuidade"
            value={p?.id ?? ""}
            onChange={(e) => set({ project: e.target.value })}
          >
            {!p && <option value="">Escolher projeto</option>}
            {options.map((item) => (
              <option key={item.id} value={item.id}>
                {item.name}
              </option>
            ))}
          </select>
        </>
      }
    >
      <ErrorBox error={projects.error} />
      <div className="continuity stack">
        {projects.loading ? (
          <Loading />
        ) : !p ? (
          <Empty>Escolha um projeto.</Empty>
        ) : id ? (
          <Session key={p.id + "-" + id} view={view} project={p.id} id={id} />
        ) : (
          <Lobby key={p.id + "-" + params.get("unidade")} p={p} view={view} />
        )}
      </div>
    </Page>
  );
}
