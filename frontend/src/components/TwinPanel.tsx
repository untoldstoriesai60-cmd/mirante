import { useState, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Activity, ArrowRight, Plus } from "lucide-react";
import { api } from "../lib/api";
import { useAsync } from "../lib/hooks";
import type { Project } from "../lib/cases";
import type { EntitySummary } from "../lib/types";
import { fmtInt, fmtDateTime } from "../lib/format";
import { root, type Facility } from "../lib/studio";
import {
  commands,
  effective,
  url,
  type Solution,
  type Twin,
  type Changes,
  type Forecast,
  type Log,
} from "../lib/solutions";
import { Badge, Card, Button, Empty, ErrorBox, Loading, Stat } from "./ui";
import { useStates } from "./Facilities";
import "./twins.css";

function Add({ project, m, done }: { project: Project; m: Solution; done: (id?: number) => void }) {
  const [params] = useSearchParams();
  const [source, setSource] = useState(!m.exercise && params.has("entity") ? "entity" : "manual");
  const [q, setQ] = useState(params.get("entity") || "");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const states = useStates();
  const facilities = useAsync(() => api.get<Facility[]>(root(project.id) + "/facilities"), [project.id]);
  const matches = useAsync(
    async () =>
      source === "entity"
        ? (await api.get<{ items: EntitySummary[] }>("/entities", { q, limit: 40 })).items
        : [],
    [source, q],
  );
  async function add(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = Object.fromEntries(new FormData(e.currentTarget)) as Record<string, string>;
    setBusy(true);
    setError("");
    try {
      const twin = await api.post<Twin>(root(project.id) + "/twins", {
        ...form,
        sector: m.key,
        capacity: Number(form.capacity),
        demand: Number(form.demand),
      });
      done(twin.id);
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <Card title={"Cadastrar · " + m.object}>
      <form className="stack studio-form" onSubmit={add}>
        <div className="grid g2">
          <label>
            Nome do gêmeo
            <input
              name="name"
              required
              maxLength={120}
              defaultValue={m.exercise ? "Exercício fictício · " + m.object : params.get("name") || ""}
            />
          </label>
          <label>
            Origem
            <select disabled={!!m.exercise} value={source} onChange={(e) => setSource(e.target.value)}>
              <option value="manual">Cadastro manual</option>
              <option value="entity">Entidade do catálogo</option>
              <option value="facility">Empresa ou ativo do projeto</option>
            </select>
          </label>
          {source === "entity" && (
            <>
              <label>
                Pesquisar entidade
                <input value={q} onChange={(e) => setQ(e.target.value)} />
              </label>
              <label>
                Vincular entidade
                <select
                  required
                  name="entity"
                  key={matches.data?.[0]?.id}
                  defaultValue={params.get("entity") || ""}
                >
                  <option value="">Selecione</option>
                  {matches.data?.map((entity) => (
                    <option key={entity.id} value={entity.id}>
                      {entity.name} · {entity.id}
                    </option>
                  ))}
                </select>
              </label>
            </>
          )}
          {source === "facility" ? (
            <label>
              Cadastro do projeto
              <select name="facility" required>
                <option value="">Selecione</option>
                {facilities.data?.map((f) => (
                  <option key={f.id} value={f.id}>
                    {f.name} · {f.uf}
                  </option>
                ))}
              </select>
              <Link to={"/atlas/cadastros?project=" + project.id}>Gerenciar cadastros</Link>
            </label>
          ) : (
            <label>
              UF
              <select
                key={String(!!states.data)}
                name="uf"
                defaultValue={params.get("uf") || project.uf || ""}
              >
                <option value="">Sem UF</option>
                {Object.keys(states.data?.states || {}).map((s) => (
                  <option key={s}>{s}</option>
                ))}
              </select>
            </label>
          )}
          <Measure m={m} />
          <label>
            Fonte e data da medição
            <input
              name="note"
              required
              maxLength={500}
              defaultValue={m.exercise ? "Exercício com dados fictícios" : ""}
              placeholder="Ex. Plano de operação de 20/06"
            />
          </label>
        </div>
        <span className="small muted">
          Registre totais operacionais sem dados pessoais. O vínculo guarda a referência do cadastro. A
          atualização das medições é manual.
        </span>
        <ErrorBox error={error || matches.error || facilities.error} />
        <div className="row gap wrap">
          <Button type="submit" variant="primary" disabled={busy || matches.loading}>
            Salvar gêmeo
          </Button>
          <Button onClick={() => done()}>Cancelar</Button>
        </div>
      </form>
    </Card>
  );
}

function Measure({ m, twin }: { m: Solution; twin?: Twin }) {
  return (
    <>
      <label>
        {m.capacity} ({m.unit})
        <input
          type="number"
          required
          min={0}
          max={100000000}
          name="capacity"
          defaultValue={twin?.capacity ?? m.exercise?.capacity}
        />
      </label>
      <label>
        {m.demand} ({m.unit})
        <input
          type="number"
          required
          min={0}
          max={100000000}
          name="demand"
          defaultValue={twin?.demand ?? m.exercise?.demand}
        />
      </label>
    </>
  );
}

function Delta({ before, after }: Changes) {
  const describe = (t: Twin) =>
    fmtInt(t.demand) + " / " + fmtInt(effective(t)) + " " + t.context.unit + (t.active ? "" : " · Pausado");
  return (
    <div className="stack">
      {after.map((t, i) => (
        <div className="row gap wrap small" key={t.id}>
          <b>{t.name}</b>{" "}
          {before[i] && (
            <>
              {describe(before[i])}
              <ArrowRight size={14} />
            </>
          )}
          {describe(t)}
        </div>
      ))}
    </div>
  );
}

function Actions({
  m,
  twin,
  list,
  path,
  done,
}: {
  m: Solution;
  twin: Twin;
  list: Twin[];
  path: string;
  done: () => void;
}) {
  const options = m.actions.filter((a) => a !== (twin.active ? "resume" : "pause"));
  const [action, setAction] = useState(options[0]);
  const [preview, setPreview] = useState<{ data: Changes; body: Record<string, unknown> }>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const targets = list.filter((t) => t.id !== twin.id && t.active && t.capacity > t.demand);
  async function run(body: Record<string, unknown>, commit = false) {
    setError("");
    setBusy(true);
    try {
      const data = await api.post<Changes>(path + "/actions?commit=" + commit, body);
      if (commit) {
        setPreview(undefined);
        done();
      } else setPreview({ data, body });
    } catch (e) {
      setPreview(undefined);
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }
  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    const body: Record<string, unknown> = { action, note: f.get("note"), version: twin.version };
    if (action === "measure")
      Object.assign(body, { capacity: Number(f.get("capacity")), demand: Number(f.get("demand")) });
    if (action === "transfer") {
      const target = targets.find((t) => t.id === Number(f.get("target")));
      if (!target) return;
      Object.assign(body, {
        amount: Number(f.get("amount")),
        target: target.id,
        target_version: target.version,
      });
    }
    run(body);
  }
  if (!action) return <Empty>Nenhuma ação disponível neste estado.</Empty>;
  return (
    <Card title="Ação no projeto" extra={<Badge>v{twin.version}</Badge>}>
      <form className="stack studio-form" onSubmit={submit} onChange={() => setPreview(undefined)}>
        <fieldset disabled={busy} className="grid g2 twins-fields">
          <label>
            Operação
            <select value={action} onChange={(e) => setAction(e.target.value as typeof action)}>
              {options.map((key) => (
                <option key={key} value={key}>
                  {commands[key]}
                </option>
              ))}
            </select>
          </label>
          {action === "measure" && <Measure m={m} twin={twin} />}
          {action === "transfer" && (
            <>
              <label>
                Destino
                <select name="target" required>
                  <option value="">{targets.length ? "Escolha um destino" : "Sem unidades com folga"}</option>
                  {targets.map((t) => (
                    <option value={t.id} key={t.id}>
                      {t.name} · {fmtInt(t.capacity - t.demand)} livres
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Quantidade
                <input required name="amount" type="number" min={1} max={twin.demand} />
              </label>
            </>
          )}
          <label>
            Justificativa
            <input required name="note" maxLength={500} />
          </label>
        </fieldset>
        <span className="muted small">
          Esta ação atualiza apenas o modelo interno. Não envia ordens a sistemas externos.
        </span>
        <ErrorBox error={error} />
        {preview ? (
          <div className="stack twin-note">
            <b>Revisão · demanda / capacidade efetiva</b>
            <Delta {...preview.data} />
            <div className="row wrap gap">
              <Button variant="primary" disabled={busy} onClick={() => run(preview.body, true)}>
                Confirmar ação
              </Button>
              <Button disabled={busy} onClick={() => setPreview(undefined)}>
                Voltar
              </Button>
            </div>
          </div>
        ) : (
          <div>
            <Button type="submit" disabled={busy}>
              Pré-visualizar ação
            </Button>
          </div>
        )}
      </form>
    </Card>
  );
}

function Results({ plan }: { plan: Forecast }) {
  const max = Math.max(1, ...plan.days.flatMap((d) => [d.demand, d.capacity]));
  const x = (i: number) => (i * 600) / Math.max(1, plan.days.length - 1);
  const y = (v: number) => 140 - (130 * v) / max;
  const line = (field: "demand" | "capacity", color: string) => (
    <polyline
      points={plan.days.map((d, i) => x(i) + "," + y(d[field])).join(" ")}
      stroke={color}
      fill="none"
      strokeWidth={2.5}
      vectorEffect="non-scaling-stroke"
    />
  );
  return (
    <div className="stack">
      <div className="grid g3">
        <Stat label="Pico sem ajuste" value={fmtInt(plan.baseline)} />
        <Stat label="Déficit máximo" value={fmtInt(plan.peak)} hint={plan.base.context.unit} />
        <Stat label="Dias em déficit" value={plan.critical} />
      </div>
      {plan.days.length > 1 && (
        <div className="twin-chart">
          <div className="row spread small">
            <span style={{ color: "#000000" }}>Capacidade</span>
            <span style={{ color: "#a25221" }}>Demanda</span>
          </div>
          <svg viewBox="0 0 600 146" role="img" aria-label="Demanda e capacidade por dia">
            <path d="M0 10H600M0 75H600M0 140H600" stroke="#e2e2e2" />
            {line("capacity", "#000000")}
            {line("demand", "#a25221")}
          </svg>
          <div className="row spread small muted">
            <span>Dia 1</span>
            <span>Escala de 0 a {fmtInt(max)}</span>
            <span>Dia {plan.days.length}</span>
          </div>
        </div>
      )}
      <div className="table-wrap" style={{ maxHeight: 230 }}>
        <table>
          <thead>
            <tr>
              {["Dia", "Demanda", "Capacidade", "Déficit sem ajuste", "Déficit ajustado"].map((s) => (
                <th key={s}>{s}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {plan.days.map((d) => (
              <tr key={d.day}>
                <td>{d.day}</td>
                <td>{fmtInt(d.demand)}</td>
                <td>{fmtInt(d.capacity)}</td>
                <td>{fmtInt(d.baseline_gap)}</td>
                <td>{fmtInt(d.gap)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function Simulator({
  exercise,
  twin,
  path,
  editable,
  reload,
}: {
  exercise: Solution["exercise"];
  twin: Twin;
  path: string;
  editable: boolean;
  reload: () => void;
}) {
  const [result, setResult] = useState<Forecast>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [saved, setSaved] = useState(false);
  const [name, setName] = useState("");
  async function run(inputs: Record<string, unknown>, save = false) {
    setBusy(true);
    setError("");
    setSaved(false);
    try {
      const r = await api.post<Forecast>(path + "/simulate?save=" + save, {
        ...inputs,
        name,
        version: twin.version,
      });
      setResult(r);
      if (save) {
        setSaved(true);
        reload();
      }
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <Card
      title="Simular capacidade"
      extra={
        <Badge>
          v{twin.version} · {twin.context.unit}
        </Badge>
      }
    >
      <div className="stack">
        <form
          className="row wrap gap studio-form"
          onChange={() => {
            setResult(undefined);
            setSaved(false);
          }}
          onSubmit={(e) => {
            e.preventDefault();
            run(Object.fromEntries([...new FormData(e.currentTarget)].map(([k, v]) => [k, Number(v)])));
          }}
        >
          <label>
            Horizonte em dias
            <input name="days" type="number" min={1} max={90} required defaultValue={exercise?.days ?? 14} />
          </label>
          <label>
            Crescimento diário (%)
            <input
              name="growth"
              type="number"
              step=".01"
              min={-50}
              max={25}
              required
              defaultValue={exercise?.growth ?? 1}
            />
          </label>
          <label>
            Indisponibilidade (%)
            <input name="outage" type="number" step=".01" min={0} max={100} required defaultValue={0} />
          </label>
          <label>
            Capacidade extra
            <input
              name="addition"
              type="number"
              min={0}
              max={100000000}
              required
              defaultValue={exercise?.addition ?? 0}
            />
          </label>
          <label>
            A partir do dia
            <input name="start" type="number" min={1} max={90} required defaultValue={exercise?.start ?? 1} />
          </label>
          <Button variant="primary" type="submit" disabled={busy}>
            Simular
          </Button>
        </form>
        <span className="small muted">
          Demanda com crescimento composto diário, arredondada para cima. A capacidade atual perde a fração
          indisponível e recebe o reforço na data selecionada. O déficit considera cada dia isoladamente.
          Cenário hipotético sem efeito operacional.
        </span>
        <ErrorBox error={error} />
        {result && (
          <>
            <Results plan={result} />
            {editable && (
              <div className="row gap wrap">
                <label className="grow">
                  Nome da simulação
                  <input
                    value={name}
                    maxLength={100}
                    onChange={(e) => {
                      setName(e.target.value);
                      setSaved(false);
                    }}
                  />
                </label>
                <Button disabled={busy || !name.trim() || saved} onClick={() => run(result.inputs, true)}>
                  {saved ? "Cenário salvo" : "Guardar cenário"}
                </Button>
              </div>
            )}
          </>
        )}
      </div>
    </Card>
  );
}

function Records({ path, rev }: { path: string; rev: number }) {
  const [pages, setPages] = useState<number[]>([]);
  const history = useAsync(
    () => api.get<Log[]>(path + "/records", { before: pages.at(-1) }),
    [path, rev, pages.at(-1)],
  );
  return (
    <Card title="Histórico da unidade">
      <div className="stack">
        <ErrorBox error={history.error} />
        {history.loading && <Loading />}
        {history.data?.map((l) => (
          <div className="stack twin-note" key={l.id}>
            <div className="row wrap gap spread">
              <b>
                {commands[l.kind]} · {l.note}
              </b>
              <span className="small muted">
                {l.actor} · {fmtDateTime(l.at)}
              </span>
            </div>
            {l.after && <Delta before={l.before || []} after={l.after} />}
            {l.scenario && (
              <details>
                <summary>
                  Versão {l.scenario.base.version} · {l.scenario.inputs.days} dias · déficit máximo de{" "}
                  {fmtInt(l.scenario.peak)}
                </summary>
                <p>
                  Demanda inicial de {l.scenario.base.demand}, capacidade de {effective(l.scenario.base)}.
                  Crescimento de {l.scenario.inputs.growth}% ao dia, perda de {l.scenario.inputs.outage}% e
                  reforço de {l.scenario.inputs.addition} a partir do dia {l.scenario.inputs.start}.
                </p>
                <Results plan={l.scenario} />
              </details>
            )}
          </div>
        ))}
        <div className="row gap">
          {pages.length > 0 && <Button onClick={() => setPages(pages.slice(0, -1))}>Mais recentes</Button>}
          {history.data?.length === 30 && (
            <Button onClick={() => setPages([...pages, history.data!.at(-1)!.id])}>Mais antigos</Button>
          )}
        </div>
      </div>
    </Card>
  );
}

function Summary({ t }: { t: Twin }) {
  return (
    <div className="twin-line stack">
      <div className="row wrap spread gap">
        <strong>{t.name}</strong>
        <Badge color={!t.active ? "#acacac" : t.demand > t.capacity ? "#efb15b" : "#50dabe"}>
          {!t.active ? "Pausado" : t.demand > t.capacity ? "Déficit" : "Em operação"}
        </Badge>
      </div>
      <div className="bar">
        <span
          style={{
            display: "block",
            height: "100%",
            background: t.demand > effective(t) ? "#e8ad55" : "#44c8af",
            width: Math.min(100, (100 * t.demand) / Math.max(1, effective(t))) + "%",
          }}
        />
      </div>
      <span className="small muted">
        {t.context.uf} · {fmtInt(t.demand)} / {fmtInt(effective(t))} {t.context.unit}
      </span>
    </div>
  );
}

export function TwinBlock({ project, sector }: { project: Project; sector: string }) {
  const twins = useAsync(
    () => api.get<Twin[]>(root(project.id) + "/twins", { sector }),
    [project.id, sector],
    30000,
  );
  return (
    <div className="stack">
      <ErrorBox error={twins.error} />
      {twins.data?.slice(0, 8).map((t) => (
        <Link className="twin-link" key={t.id} to={url(project.id, sector, t.id)}>
          <Summary t={t} />
        </Link>
      ))}
      <Link to={url(project.id, sector) + "&aba=unidades"}>Abrir gêmeos digitais</Link>
    </div>
  );
}

export default function TwinPanel({ project, m }: { project: Project; m: Solution }) {
  const [params, setParams] = useSearchParams();
  const apiRoot = root(project.id) + "/twins";
  const twins = useAsync(() => api.get<Twin[]>(apiRoot, { sector: m.key }), [project.id, m.key]);
  const [rev, setRev] = useState(0);
  const [notice, setNotice] = useState("");
  const [adding, setAdding] = useState(project.can_edit && params.has("novo"));
  const list = twins.data || [];
  const twin = params.has("twin") ? list.find((t) => t.id === Number(params.get("twin"))) : list[0];
  function choose(id?: number) {
    setAdding(false);
    setNotice("");
    setParams({
      project: String(project.id),
      setor: m.key,
      aba: "unidades",
      ...(id ? { twin: String(id) } : {}),
    });
  }
  const path = apiRoot + "/" + twin?.id;
  return (
    <div className="stack">
      <div className="twin-note row spread gap wrap">
        <span className="small">
          {m.exercise && <b>Exercício fictício · </b>}
          {m.guide}
        </span>
        {project.can_edit && !adding && (
          <Button small variant="primary" onClick={() => setAdding(true)}>
            <Plus size={14} />
            Novo gêmeo
          </Button>
        )}
      </div>
      {adding && (
        <Add
          project={project}
          m={m}
          done={(id) => {
            choose(id);
            if (id) twins.reload();
          }}
        />
      )}
      <ErrorBox error={twins.error} />
      {twins.loading && !twins.data ? (
        <Loading />
      ) : list.length === 0 ? (
        !adding && (
          <Empty>Cadastre a primeira unidade para comparar demanda e capacidade nesta solução.</Empty>
        )
      ) : (
        <div className="grid twin-workspace">
          <div className="stack">
            <b className="small muted">Demanda / capacidade · {list.length} unidades</b>
            {list.map((t) => (
              <button
                key={t.id}
                className="twin-select"
                aria-pressed={twin?.id === t.id}
                onClick={() => choose(t.id)}
              >
                <Summary t={t} />
              </button>
            ))}
          </div>
          {twin ? (
            <div className="stack" key={twin.id + "-" + twin.version}>
              <div className="row gap spread wrap">
                <h2>{twin.name}</h2>
                {project.can_edit && !m.exercise && (
                  <Link
                    className="btn btn-sm"
                    to={
                      "/nucleo/acoes?project=" +
                      project.id +
                      "&unidade=" +
                      twin.id +
                      "&versao=" +
                      twin.version
                    }
                  >
                    Criar ação
                  </Link>
                )}
                {project.can_edit && !m.exercise && (
                  <Link className="btn btn-sm" to={"/defesa/prontidao?project="+project.id+"&unidade="+twin.id}>
                    Acompanhar na Defesa
                  </Link>
                )}
                <Button
                  small
                  onClick={() => {
                    twins.reload();
                    setRev(rev + 1);
                  }}
                >
                  <Activity size={14} />
                  Atualizar
                </Button>
              </div>
              <div className="small muted">
                {twin.context.origin && (
                  <>
                    {twin.context.entity ? (
                      <Link to={"/entity/" + encodeURIComponent(twin.context.entity)}>
                        {twin.context.origin}
                      </Link>
                    ) : (
                      twin.context.origin
                    )}{" "}
                    ·{" "}
                  </>
                )}
                Última medição ou ação em {fmtDateTime(twin.updated_at)} · {twin.context.unit}
              </div>
              <div className="grid g3">
                <Stat
                  label={m.capacity}
                  value={fmtInt(effective(twin))}
                  hint={!twin.active ? "Pausado · nominal " + twin.capacity : undefined}
                />
                <Stat label={m.demand} value={fmtInt(twin.demand)} />
                <Stat
                  label="Saldo"
                  value={fmtInt(effective(twin) - twin.demand)}
                  accent={effective(twin) < twin.demand ? "#ecae56" : "#000000"}
                />
              </div>
              {notice && <span role="status">{notice}</span>}
              {project.can_edit && (
                <Actions
                  m={m}
                  twin={twin}
                  list={list}
                  path={path}
                  done={() => {
                    setNotice("Ação registrada no histórico.");
                    twins.reload();
                    setRev(rev + 1);
                  }}
                />
              )}
              <Simulator
                exercise={m.exercise}
                twin={twin}
                path={path}
                editable={project.can_edit}
                reload={() => setRev(rev + 1)}
              />
              <Records path={path} rev={rev} />
            </div>
          ) : (
            <Empty>Selecione uma unidade deste projeto.</Empty>
          )}
        </div>
      )}
    </div>
  );
}
