import { useState } from "react";
import { Link } from "react-router-dom";
import { Button, ErrorBox } from "../components/ui";
import { api } from "../lib/api";
import { download } from "../lib/solutions";
import { fmtDateTime } from "../lib/format";
import {
  type Claim,
  type Grade,
  type Context,
  type Log,
  brief,
  rooms,
  count,
  stateNames,
  errorLabel,
} from "../lib/readiness";

function Score({ ctx, grade }: { ctx: Context; grade: Grade }) {
  return (
    <div className="cr-score" role="status">
      <h3 className={grade.score === 100 ? "cr-ok" : "cr-unknown"}>
        {grade.score}% · {grade.correct} de {grade.total} serviços consistentes
      </h3>
      {grade.checks.map((c, i) =>
        c.errors.length ? (
          <div key={c.key}>
            <Link to={ctx.go("graph", ctx.frame.rows[i].ref)}>{ctx.frame.rows[i].name}</Link> ·{" "}
            {c.errors.join(" / ")}
          </div>
        ) : null,
      )}
      <small>
        Regra {grade.rule} · cada serviço precisa de referência, situação e quantidade corretas. Omissões
        contam como erro.
      </small>
    </div>
  );
}
function Author({ ctx }: { ctx: Context }) {
  const { room, project, frame, post, busy } = ctx;
  const endpoint = rooms(project) + "/" + room.id;
  const [rows, set] = useState<Claim[]>([]);
  const [grade, show] = useState<Grade>();
  const [source, label] = useState("");
  const [error, fail] = useState("");
  const [waiting, wait] = useState(false);
  const [sent, confirm] = useState(false);
  const disabled = !ctx.active || waiting || busy;
  function change(next: Claim[], name = "Preenchimento manual") {
    set(next);
    show(undefined);
    label(name);
    confirm(false);
    fail("");
  }
  async function run(method: "evaluate" | "suggest") {
    wait(true);
    fail("");
    try {
      if (method === "suggest") {
        const result = await api.post<{ rows: Claim[]; evaluation: Grade }>(endpoint + "/suggest", {
          frame: frame.number,
        });
        change(result.rows, "Proposta do Ollama");
        show(result.evaluation);
      } else show(await api.post<Grade>(endpoint + "/evaluate", { frame: frame.number, rows }));
    } catch (e) {
      fail(errorLabel(e));
    } finally {
      wait(false);
    }
  }
  return (
    <section className="cr-panel stack">
      <div className="row wrap spread gap">
        <h2>Relatório de continuidade</h2>
        <div className="row wrap gap">
          <Button disabled={disabled} onClick={() => change([])}>
            Limpar
          </Button>
          <Button
            disabled={disabled}
            onClick={() =>
              change(
                frame.rows.map(({ key, ref, state, gap }) => ({ key, ref, state, gap })),
                "Cálculo local",
              )
            }
          >
            Usar dados do corte
          </Button>
          <Button disabled={disabled} onClick={() => run("suggest")}>
            Propor com Ollama
          </Button>
        </div>
      </div>
      <small>
        Preencha as conclusões ou substitua o rascunho com um dos métodos acima. O modelo configurado recebe
        apenas códigos e contagens agregadas. A avaliação usa regras locais.
      </small>
      <ErrorBox error={error} />
      {frame.rows.map((f) => {
        const row = rows.find((r) => r.key === f.key);
        function patch(update: Partial<Claim>) {
          change([
            ...rows.filter((r) => r.key !== f.key),
            { key: f.key, ref: f.ref, state: "unknown" as const, gap: null, ...row, ...update },
          ]);
        }
        return (
          <div className="cr-claim" key={f.key}>
            <div>
              <b>{f.name}</b>
              <small>
                {count(f.demand)} pedidos / {count(f.capacity)} disponíveis · {f.unit}
              </small>
            </div>
            <label>
              Conclusão · {f.name}
              <select
                disabled={disabled}
                value={row?.state ?? ""}
                onChange={(e) => {
                  const value = e.target.value as Claim["state"] | "";
                  if (!value) change(rows.filter((r) => r.key !== f.key));
                  else patch({ state: value, gap: value === "unknown" ? null : 0 });
                }}
              >
                <option value="">Sem conclusão</option>
                {Object.entries(stateNames).map(([k, v]) => (
                  <option value={k} key={k}>
                    {v}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Falta · {f.ref}
              <input
                type="number"
                min={0}
                max={100000000}
                disabled={!row || row.state === "unknown" || disabled}
                placeholder="ND"
                value={row?.gap ?? ""}
                onChange={(e) => patch({ gap: e.target.value === "" ? null : Number(e.target.value) })}
              />
            </label>
            <label>
              Referência · {f.name}
              <select
                disabled={!row || disabled}
                value={row?.ref ?? f.ref}
                onChange={(e) => patch({ ref: e.target.value })}
              >
                {row && !frame.rows.some((r) => r.ref === row.ref) && <option>{row.ref}</option>}
                {frame.rows.map((r) => (
                  <option key={r.ref} value={r.ref}>
                    {r.ref} · {r.source}
                  </option>
                ))}
              </select>
            </label>
          </div>
        );
      })}
      <div className="row wrap spread gap">
        <small>
          {waiting ? "Processando…" : source} · {rows.length} de {frame.rows.length} conclusões
        </small>
        <div className="row wrap gap">
          <Button disabled={disabled || !rows.length} onClick={() => run("evaluate")}>
            Avaliar agora
          </Button>
          <Button
            variant="primary"
            disabled={disabled || !grade || !rows.length || sent}
            onClick={async () => {
              if (await post("reports", { rows })) confirm(true);
            }}
          >
            Registrar relatório
          </Button>
        </div>
      </div>
      {grade && <Score ctx={ctx} grade={grade} />}
      {sent && <div role="status">Relatório registrado no diário. Consulte o parecer abaixo.</div>}
    </section>
  );
}

function RecordView({ ctx, item }: { ctx: Context; item: Log }) {
  const { room, frame, go, events, active, post, busy } = ctx;
  const review = events.find((e) => e.kind === "review" && e.report === item.id);
  const [text, set] = useState("");
  return (
    <section className="cr-panel stack">
      <div className="row wrap spread gap">
        <h3>
          Relatório #{item.id} · {item.author}
        </h3>
        <div className="row wrap gap">
          <Link to={go("graph", "e" + item.id)}>Ver vínculos</Link>
          <Button
            small
            onClick={() =>
              download(
                "relatorio-" + room.id + "-" + item.id + ".txt",
                brief(room, frame, item, review),
                "text/plain;charset=utf-8",
              )
            }
          >
            Baixar TXT
          </Button>
        </div>
      </div>
      <small>
        {fmtDateTime(item.at)} · {frame.label}
      </small>
      <Score ctx={ctx} grade={item.evaluation!} />
      <div className="cr-scroll">
        <table>
          <thead>
            <tr>
              <th>Serviço</th>
              <th>Fonte citada</th>
              <th>Conclusão</th>
              <th>Falta declarada</th>
              <th>Falta calculada</th>
            </tr>
          </thead>
          <tbody>
            {frame.rows.map((f) => {
              const row = item.rows?.find((r) => r.key === f.key);
              return (
                <tr key={f.key}>
                  <td>
                    <Link to={go("graph", f.ref)}>
                      {f.name} · {f.ref}
                    </Link>
                  </td>
                  <td>{row?.ref ?? "—"}</td>
                  <td>{row ? stateNames[row.state] : "Omitido"}</td>
                  <td>{row ? count(row.gap) : "—"}</td>
                  <td>
                    {count(f.gap)} {f.unit}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      {review ? (
        <div className="cr-note">
          <b>
            {review.decision === "accepted" ? "Aceito" : "Devolvido"} · {review.author}
          </b>
          <div>{review.text}</div>
          <small>
            {review.independent ? "Revisão independente" : "Conferência individual"} ·{" "}
            {fmtDateTime(review.at)}
          </small>
        </div>
      ) : !active ? (
        <small>Sem parecer registrado.</small>
      ) : room.independent && item.author === room.me ? (
        <p>Aguardando revisão por outra conta do projeto.</p>
      ) : (
        <>
          <label>
            Parecer sobre o relatório #{item.id}
            <textarea value={text} maxLength={500} rows={2} onChange={(e) => set(e.target.value)} />
          </label>
          <div className="row gap wrap">
            {(["returned", "accepted"] as const).map((d) => (
              <Button
                key={d}
                disabled={busy || !text.trim() || (d === "accepted" && item.evaluation?.score !== 100)}
                onClick={() => post("reviews", { text, report: item.id, decision: d })}
              >
                {d === "accepted" ? "Aceitar relatório" : "Devolver para correção"}
              </Button>
            ))}
          </div>
        </>
      )}
    </section>
  );
}
export default function Reports({ ctx, selected }: { ctx: Context; selected: string }) {
  const list = ctx.events.filter((e) => e.kind === "report").reverse();
  const focus = list.find((e) => "e" + e.id === selected);
  return (
    <>
      {focus && <RecordView ctx={ctx} item={focus} key={focus.id} />}
      {ctx.room.writable && ctx.frame.number === ctx.room.frames.length && ctx.room.status !== "closed" && (
        <Author ctx={ctx} />
      )}
      {list.length === 0 && <small>Este corte ainda não tem relatórios registrados.</small>}
      {list
        .filter((e) => e !== focus)
        .map((e) => (
          <RecordView ctx={ctx} item={e} key={e.id} />
        ))}
    </>
  );
}
