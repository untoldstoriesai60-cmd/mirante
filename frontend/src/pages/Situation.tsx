import { useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api } from "../lib/api";
import { useAsync } from "../lib/hooks";
import type { Project, Projects } from "../lib/cases";
import { fmtDateTime } from "../lib/format";
import { download } from "../lib/solutions";
import { Button, Card, Empty, ErrorBox, Loading, Page } from "../components/ui";
import "../defesa/sala.js";
import style from "../defesa/sala.css?raw";

type Scenario = { fingerprint: string; sites: { id: string; name: string }[] };
type Sign = { by: string; at: string; independent: boolean };
const decisions = {
  accepted: "Aceito para o próximo turno",
  capacity: "Rever capacidade",
  stock: "Rever distribuição de kits",
  reports: "Rever contagens ausentes",
};
const reasons = {
  demand: "Procura por vagas",
  stock: "Falta de kits",
  anticipate: "Preparação para o próximo turno",
  revision: "Revisão do plano",
};
type Plan = {
  entries: { site: string; step: number; reason: keyof typeof reasons; modules: number; packs: number }[];
  fingerprint: string;
};
type Summary = {
  id: number;
  author: string;
  created: string;
  digest: string;
  parent: number | null;
  version: number;
  review: (Sign & { decision: keyof typeof decisions }) | null;
  receipt: Sign | null;
  metrics: { peak: number; shortage: number; absent: number; modules: number; packs: number };
  count: number;
  fingerprint: string;
};
type Archive = Summary & {
  plan: Plan;
  result: {
    frames: {
      step: number;
      gap: number;
      missing: number;
      reported: number;
      rows: { site: string; people: number | null }[];
    }[];
  };
};
type Log = { items: Summary[]; independent: boolean; more: boolean };
type DeskProps = { project: Project; scenario: Scenario };
const root = (project: Project) => "/projects/" + project.id + "/shelter-plans";
const room = (p: Project) => "/defesa/sala?project=" + p.id;
const log = (p: Project) => "/defesa/turnos?project=" + p.id;
const hour = (i: number) =>
  "Dia " + (1 + Math.floor((i + 1) / 4)) + " · " + String(((i + 1) * 6) % 24).padStart(2, "0") + "h";

function Room({ project, scenario, origin }: { origin?: Archive } & DeskProps) {
  const holder = useRef<HTMLDivElement>(null);
  const [message, tell] = useState("");
  const [failure, fail] = useState("");
  const [saved, record] = useState<number>();
  useEffect(() => {
    let pending = false,
      revision = 0,
      live = true;
    let parent = origin?.id;
    const desk = document.createElement("mirante-sala") as HTMLElement & {
      start: (c: Scenario, css: string, editable: boolean, plan?: Plan) => void;
    };
    desk.addEventListener("adjust", () => {
      revision++;
      record(undefined);
      fail("");
      tell(
        project.can_edit
          ? "Alterações locais. Baixe o plano ou registre uma versão antes de sair."
          : "Alterações locais. Baixe o plano antes de sair.",
      );
    });
    desk.addEventListener("saveplan", async (e) => {
      if (pending || !project.can_edit) return;
      pending = true;
      const before = revision;
      try {
        fail("");
        tell("Registrando plano…");
        const data = await api.post<Summary>(root(project), {
          plan: (e as CustomEvent<Plan>).detail,
          parent,
        });
        if (!live) return;
        if (revision === before) parent = data.id;
        record(data.id);
        tell(
          "Plano #" +
            data.id +
            " registrado para revisão." +
            (revision !== before ? " Edições posteriores ainda não salvas." : ""),
        );
      } catch (error) {
        if (live) {
          tell("");
          fail(String(error));
        }
      } finally {
        pending = false;
      }
    });
    holder.current?.replaceChildren(desk);
    desk.start(scenario, style, project.can_edit, origin?.plan);
    return () => {
      live = false;
      desk.remove();
    };
  }, [project, scenario, origin]);
  return (
    <>
      <div className="row gap wrap spread small">
        <span className="muted" aria-live="polite">
          {message ||
            (origin
              ? "Cópia editável do plano #" + origin.id + ". O registro original será mantido."
              : project.can_edit
                ? "Somente o registro explícito compartilha decisões com o projeto."
                : "Consulta e simulação local. Este projeto está em modo de leitura.")}
        </span>
        <Link to={log(project)}>Planos e turnos</Link>
        {saved && <Link to={log(project) + "&plano=" + saved}>Conferir plano #{saved}</Link>}
      </div>
      <ErrorBox error={failure} />
      <div ref={holder} />
    </>
  );
}

function Workspace({ project, scenario, origin }: { origin: number } & DeskProps) {
  const stored = useAsync(
    () => (origin ? api.get<Archive>(root(project) + "/" + origin) : Promise.resolve(undefined)),
    [origin, project.id],
  );
  if (stored.error) return <ErrorBox error={stored.error} />;
  if (stored.loading) return <Loading />;
  if (origin && stored.data?.fingerprint !== scenario.fingerprint)
    return <Empty>Este plano exige outra edição do cenário.</Empty>;
  return <Room project={project} scenario={scenario} origin={stored.data} />;
}

function Review({
  item,
  project,
  scenario,
  username,
  independent,
  reload,
}: DeskProps & {
  item: Archive;
  username: string;
  independent: boolean;
  reload: () => void;
}) {
  const [checked, check] = useState(false);
  const [answer, choose] = useState("");
  const [error, fail] = useState("");
  const [busy, setBusy] = useState(false);
  const { review, receipt, plan, metrics } = item;
  const received = !!receipt;
  const acceptable = review?.decision === "accepted";
  const allowed =
    project.can_edit &&
    !received &&
    (!review || acceptable) &&
    (!independent || (review ? review.independent && review.by !== username : item.author !== username));
  async function submit() {
    if (!allowed || !checked || (!review && !answer) || busy) return;
    setBusy(true);
    fail("");
    try {
      await api.post(root(project) + "/" + item.id + (review ? "/receive" : "/review"), {
        version: item.version,
        checked_gaps: checked,
        ...(review ? {} : { decision: answer }),
      });
      reload();
    } catch (e) {
      fail(String(e));
    } finally {
      setBusy(false);
    }
  }
  const label = (id: string) => scenario.sites.find((s) => s.id === id)?.name ?? id;
  const signature = (s: Sign) =>
    s.by +
    " · " +
    fmtDateTime(s.at) +
    " · " +
    (s.independent ? "Contas distintas" : "Conferência individual");
  return (
    <Card title={"Plano #" + item.id + (item.parent ? " · a partir de #" + item.parent : "")}>
      <div className="stack">
        <div className="row spread wrap gap">
          <span>
            {item.author} · {fmtDateTime(item.created)}
          </span>
          <div className="row wrap gap">
            <Button
              small
              onClick={() => download("mirante-cedro-" + item.id + ".json", JSON.stringify(plan, null, 2))}
            >
              Baixar plano
            </Button>
            {scenario.fingerprint === item.fingerprint && (
              <Link to={room(project) + "&origem=" + item.id}>Reabrir como cópia</Link>
            )}
          </div>
        </div>
        <b>
          Pico informado de {metrics.peak} vagas em falta · {metrics.shortage} kits em falta nas 48 h
        </b>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                {["Horário", "Abrigo", "Vagas extras", "Kits extras", "Motivo"].map((k) => (
                  <th key={k}>{k}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {plan.entries.map((e) => (
                <tr key={e.site + e.step}>
                  <td>{hour(e.step)}</td>
                  <td>{label(e.site)}</td>
                  <td>{10 * e.modules}</td>
                  <td>{10 * e.packs}</td>
                  <td>{reasons[e.reason]}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <details>
          <summary>Resultado do servidor · conferir os nove horários</summary>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  {["Horário", "Contagens", "Vagas em falta", "Kits em falta"].map((k) => (
                    <th key={k}>{k}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {item.result.frames.map((f) => (
                  <tr key={f.step}>
                    <td>{hour(f.step)}</td>
                    <td>{f.reported}/5</td>
                    <td>{f.gap}</td>
                    <td>{f.missing}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <span className="small muted digest">SHA-256 do plano · {item.digest}</span>
        </details>
        <div className="summary-row">
          <b>Sem contagem de pessoas</b>
          {item.result.frames.flatMap((f) =>
            f.rows
              .filter((r) => r.people === null)
              .map((r) => (
                <div key={r.site + f.step}>
                  {hour(f.step)} · {label(r.site)}
                </div>
              )),
          )}
        </div>
        {review && (
          <p>
            {decisions[review.decision]} · {signature(review)}
          </p>
        )}
        {receipt && <p>Recebimento confirmado · {signature(receipt)}</p>}
        {allowed ? (
          <div className="stack">
            <label className="row gap">
              <input type="checkbox" checked={checked} onChange={(e) => check(e.target.checked)} />
              Conferi os períodos sem contagem e o efeito das decisões.
            </label>
            <div className="row wrap gap">
              {!review && (
                <select
                  aria-label="Conclusão sobre o plano"
                  value={answer}
                  onChange={(e) => choose(e.target.value)}
                >
                  <option value="">Escolha uma conclusão</option>
                  {Object.entries(decisions).map(([k, v]) => (
                    <option value={k} key={k}>
                      {v}
                    </option>
                  ))}
                </select>
              )}
              <Button variant="primary" disabled={busy || !checked || (!review && !answer)} onClick={submit}>
                {review ? "Confirmar recebimento" : "Registrar revisão"}
              </Button>
            </div>
            <small className="muted">
              A confirmação fica registrada. Para alterar o plano, reabra uma cópia.
            </small>
            <ErrorBox error={error} />
          </div>
        ) : (
          !received && (
            <small className="muted">
              {review && !acceptable
                ? "Registre um plano corrigido a partir desta cópia."
                : !project.can_edit
                  ? "Apenas leitura."
                  : review && !review.independent
                    ? "Plano revisado sem autenticação. O recebimento autenticado exige uma revisão independente."
                    : "Aguardando outra conta com permissão de escrita."}
            </small>
          )
        )}
      </div>
    </Card>
  );
}

function History({ project, scenario, username }: DeskProps & { username: string }) {
  const [params] = useSearchParams();
  const [cursors, change] = useState<number[]>([]);
  const before = cursors.at(-1);
  const data = useAsync(() => api.get<Log>(root(project), { before }), [project.id, before]);
  const id = Number(params.get("plano")) || data.data?.items[0]?.id;
  const details = useAsync(
    () => (id ? api.get<Archive>(root(project) + "/" + id) : Promise.resolve(undefined)),
    [project.id, id],
  );
  function reload() {
    data.reload();
    details.reload();
  }
  return (
    <div className="defense-room stack">
      <div className="row spread gap wrap">
        <Link to={room(project)}>Abrir sala de situação</Link>
        <Button small onClick={reload}>
          Atualizar registros
        </Button>
      </div>
      <ErrorBox error={data.error || details.error} />
      {data.loading && <Loading />}
      {data.data && (
        <>
          <span className="muted small">
            {data.data.independent
              ? "A revisão exige outra conta. Quem revisou não pode confirmar o recebimento."
              : "Modo individual sem login. As confirmações simulam uma passagem de turno."}
          </span>
          {data.data.items.length === 0 ? (
            <Empty>Registre um plano de exercício na sala de situação para começar.</Empty>
          ) : (
            <Card title="Passagens de turno">
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Plano</th>
                      <th>Autor</th>
                      <th>Decisões</th>
                      <th>Situação</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.data.items.map((s) => (
                      <tr key={s.id}>
                        <td>
                          <Link to={log(project) + "&plano=" + s.id}>Plano #{s.id}</Link>
                        </td>
                        <td>{s.author}</td>
                        <td>{s.count}</td>
                        <td>
                          {s.receipt ? "Recebido" : s.review ? decisions[s.review.decision] : "Em revisão"}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Card>
          )}
          <div className="row wrap gap">
            {!!before && (
              <Button small onClick={() => change(cursors.slice(0, -1))}>
                Mais recentes
              </Button>
            )}
            {data.data.more && (
              <Button small onClick={() => change([...cursors, data.data!.items.at(-1)!.id])}>
                Mais antigos
              </Button>
            )}
          </div>
          {details.loading ? (
            <Loading />
          ) : (
            !details.error &&
            details.data?.id === id &&
            details.data && (
              <Review
                key={id + "-" + details.data.version}
                project={project}
                scenario={scenario}
                username={username}
                item={details.data}
                independent={data.data.independent}
                reload={reload}
              />
            )
          )}
        </>
      )}
    </div>
  );
}
function Board({ project, history, username }: { project: Project; history: boolean; username: string }) {
  const [params] = useSearchParams();
  const scenario = useAsync(() => api.get<Scenario>(root(project) + "/scenario"), [project.id]);
  const origin = Number(params.get("origem")) || 0;
  if (scenario.error) return <ErrorBox error={scenario.error} />;
  if (!scenario.data) return <Loading />;
  return history ? (
    <History project={project} scenario={scenario.data} username={username} />
  ) : (
    <Workspace key={origin} project={project} scenario={scenario.data} origin={origin} />
  );
}
export default function Situation({ history = false }: { history?: boolean }) {
  const projects = useAsync(() => api.get<Projects>("/projects"));
  const [params, setParams] = useSearchParams();
  const options = projects.data?.projects ?? [];
  const project = params.has("project")
    ? options.find((p) => p.id === Number(params.get("project")))
    : options[0];
  return (
    <Page
      title={history ? "Planos e turnos" : "Sala de situação"}
      subtitle="Mirante Defesa · Treinamento de defesa civil"
      actions={
        <select
          aria-label="Projeto de treinamento"
          value={project?.id ?? ""}
          onChange={(e) => setParams({ project: e.target.value })}
        >
          {!project && <option value="">Escolher projeto</option>}
          {options.map((p) => (
            <option key={p.id} value={p.id}>
              {p.name}
            </option>
          ))}
        </select>
      }
    >
      <ErrorBox error={projects.error} />
      {projects.loading ? (
        <Loading />
      ) : project ? (
        <Board key={project.id} project={project} username={projects.data!.username} history={history} />
      ) : (
        <Empty>Escolha um projeto de treinamento.</Empty>
      )}
    </Page>
  );
}
