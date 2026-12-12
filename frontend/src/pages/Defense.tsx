import { useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api } from "../lib/api";
import type { Project, Projects } from "../lib/cases";
import { useAsync } from "../lib/hooks";
import { fmtDateTime, fmtInt } from "../lib/format";
import { download } from "../lib/solutions";
import { Button, Card, Empty, ErrorBox, Loading, Page } from "../components/ui";
import "../defesa/oficina.js";

interface Inputs {
  format: "mirante.kits/v1";
  opening: number;
  receipts: number[];
  demand: number[];
  extra: number;
  day: number;
}

const findings = {
  reproduced: "Resultado reproduzido",
  check_demand: "Rever demanda",
  check_receipts: "Rever entregas",
  check_balance: "Rever cálculo do saldo",
};

type Finding = keyof typeof findings;
type Numbers = { baseline: number; shortage: number; balance: number };
interface Round {
  id: number;
  created_at: string;
  version: number;
  author: string;
  assumptions: Inputs;
  result: Numbers & { days: (Numbers & { day: number })[] };
  fingerprint: string;
  review: { reviewer: string; finding: Finding; at: string; independent: boolean } | null;
}
type History = { items: Round[]; more: boolean; independent: boolean };
const root = (id: number) => `/projects/${id}/relief-exercises`;

function Workshop({ project }: { project: Project }) {
  const el = useRef<HTMLDivElement>(null);
  const [info, setInfo] = useState("");
  const [error, setError] = useState("");
  useEffect(() => {
    const panel = document.createElement("mirante-oficina");
    if (project.can_edit) panel.setAttribute("can-record", "");
    let revision = 0;
    let pending = false;
    panel.addEventListener("adjust", () => {
      revision++;
      setInfo("");
      setError("");
    });
    panel.addEventListener("record", async (e) => {
      if (pending || !project.can_edit) return;
      const request = revision;
      pending = true;
      setError("");
      setInfo("Registrando no projeto…");
      try {
        const data = await api.post<Round>(root(project.id), (e as CustomEvent<Inputs>).detail);
        setInfo(
          "Rodada " +
            data.id +
            " registrada." +
            (request !== revision ? " As alterações posteriores ainda não foram salvas." : ""),
        );
      } catch (ex) {
        setInfo("");
        setError(String(ex));
      } finally {
        pending = false;
      }
    });
    el.current?.replaceChildren(panel);
    return () => panel.remove();
  }, [project.id, project.can_edit]);
  return (
    <>
      <div ref={el} />
      <div aria-live="polite" className="notes">
        {info}
      </div>
      <ErrorBox error={error} />
      <div className="row gap wrap spread small muted">
        <span>
          {project.can_edit
            ? "Apenas as rodadas registradas entram no histórico do projeto."
            : "Modo de leitura. Você pode simular e baixar os resultados localmente."}
        </span>
        <Link to={"/defesa/rodadas?project=" + project.id}>Ver rodadas e revisões</Link>
      </div>
    </>
  );
}

function RecordCard({
  round,
  project,
  independent,
  username,
  reload,
}: {
  round: Round;
  project: Project;
  independent: boolean;
  username: string;
  reload: () => void;
}) {
  const [finding, setFinding] = useState("");
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState("");
  const { result: r, assumptions: x, review } = round;
  async function submit() {
    if (!finding) return;
    setBusy(true);
    setFailure("");
    try {
      await api.post(root(project.id) + "/" + round.id + "/review", { version: round.version, finding });
      reload();
    } catch (ex) {
      setFailure(String(ex));
    } finally {
      setBusy(false);
    }
  }
  return (
    <Card
      title={"Rodada " + round.id}
      extra={<span className="small muted">{fmtDateTime(round.created_at)}</span>}
    >
      <div className="stack">
        <div className="row spread gap wrap">
          <b>
            Falta semanal · {fmtInt(r.baseline)} → {fmtInt(r.shortage)} kits
          </b>
          <Button
            small
            onClick={() => download("mirante-kits-" + round.id + ".json", JSON.stringify(x, null, 2))}
          >
            Baixar premissas
          </Button>
        </div>
        <span className="small muted">
          Registro de {round.author} · {fmtInt(x.opening)} kits no início · {fmtInt(x.extra)} extras no dia{" "}
          {x.day} · Saldo final de {fmtInt(r.balance)}
        </span>
        <details>
          <summary>Conferir os sete dias e a identificação do arquivo</summary>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  {["Dia", "Demanda", "Entregas", "Extra", "Saldo", "Falta", "Falta sem extra"].map((s) => (
                    <th key={s}>{s}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {r.days.map((d, i) => (
                  <tr key={d.day}>
                    {[
                      d.day,
                      x.demand[i],
                      x.receipts[i],
                      x.day === d.day ? x.extra : 0,
                      d.balance,
                      d.shortage,
                      d.baseline,
                    ].map((value, index) => (
                      <td key={index}>{fmtInt(value)}</td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="digest small">SHA-256 das premissas normalizadas · {round.fingerprint}</div>
        </details>
        {review ? (
          <div className="notes">
            {findings[review.finding]} ·{" "}
            {review.independent ? "Revisão por outra conta" : "Conferência individual"} · {review.reviewer} ·{" "}
            {fmtDateTime(review.at)}
          </div>
        ) : !project.can_edit || (independent && username === round.author) ? (
          <span className="small muted">Aguardando revisão de outra conta com permissão de escrita.</span>
        ) : (
          <div className="stack">
            <div className="row gap wrap">
              <select
                aria-label={"Resultado da revisão " + round.id}
                value={finding}
                onChange={(e) => setFinding(e.target.value)}
              >
                <option value="">Selecione a conclusão</option>
                {Object.entries(findings).map(([key, name]) => (
                  <option key={key} value={key}>
                    {name}
                  </option>
                ))}
              </select>
              <Button small disabled={busy || !finding} onClick={submit}>
                Confirmar revisão
              </Button>
            </div>
            <small className="muted">
              A conclusão fica registrada e não pode ser substituída. Uma correção exige uma nova rodada.
            </small>
          </div>
        )}
        <ErrorBox error={failure} />
      </div>
    </Card>
  );
}

function Rounds({ project, username }: { project: Project; username: string }) {
  const [cursors, setCursors] = useState<number[]>([]);
  const before = cursors.at(-1);
  const history = useAsync(() => api.get<History>(root(project.id), { before }), [project.id, before]);
  const data = history.data;
  return (
    <>
      <div className="summary-row row spread gap wrap">
        <span className="small">
          Baixe as premissas, refaça o exercício e compare os sete dias.{" "}
          {data &&
            (data.independent
              ? "A revisão requer uma segunda conta."
              : "Sem login, a conferência é individual.")}
        </span>
        <Button small disabled={history.loading} onClick={history.reload}>
          Atualizar histórico
        </Button>
      </div>
      <ErrorBox error={history.error} />
      {history.loading && !data && <Loading />}
      {data &&
        (data.items.length === 0 ? (
          <Empty>Registre uma rodada na oficina humanitária para iniciar a revisão.</Empty>
        ) : (
          data.items.map((row) => (
            <RecordCard
              project={project}
              round={row}
              independent={data.independent}
              username={username}
              key={row.id}
              reload={history.reload}
            />
          ))
        ))}
      <div className="row wrap gap">
        {before !== undefined && (
          <Button onClick={() => setCursors(cursors.slice(0, -1))}>Mais recentes</Button>
        )}
        {data?.more && (
          <Button onClick={() => setCursors([...cursors, data.items[data.items.length - 1].id])}>
            Mais antigas
          </Button>
        )}
      </div>
    </>
  );
}

export default function Defense({ history = false }: { history?: boolean }) {
  const projects = useAsync(() => api.get<Projects>("/projects"));
  const [params, setParams] = useSearchParams();
  const options = projects.data?.projects ?? [];
  const project = params.has("project")
    ? options.find((p) => p.id === Number(params.get("project")))
    : options[0];
  const route = history ? "/defesa" : "/defesa/rodadas";
  return (
    <Page
      title={history ? "Rodadas e revisões" : "Oficina humanitária"}
      subtitle="Mirante Defesa · Apoio civil e capacitação"
      actions={
        <select
          aria-label="Projeto de treinamento"
          value={project?.id ?? ""}
          onChange={(e) => setParams({ project: e.target.value })}
        >
          {!project && <option value="">Selecione o projeto</option>}
          {options.map((p) => (
            <option key={p.id} value={p.id}>
              {p.name}
            </option>
          ))}
        </select>
      }
    >
      <div className="defense-room stack" key={project?.id}>
        <ErrorBox error={projects.error} />
        {projects.loading ? (
          <Loading />
        ) : !project ? (
          <Empty>Escolha um projeto disponível para o treinamento.</Empty>
        ) : (
          <>
            <div className="row wrap gap spread">
              <Link className="btn btn-sm" to={route + "?project=" + project.id}>
                {history ? "Abrir oficina" : "Rodadas e revisões"}
              </Link>
              <Link to={"/defesa/sala?project=" + project.id}>Sala de situação</Link>
              <Link to={"/solucoes?project=" + project.id}>Modelos de capacidade no Núcleo</Link>
            </div>
            {history ? (
              <Rounds project={project} username={projects.data!.username} />
            ) : (
              <Workshop project={project} />
            )}
          </>
        )}
      </div>
    </Page>
  );
}
