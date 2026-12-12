import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { ArrowUpRight, MessageSquare, ScanSearch } from "lucide-react";
import { type Fact, type Context, count, stateNames, path } from "../lib/readiness";
import { fmtDateTime } from "../lib/format";
import { planPath } from "../lib/plans";
import { url } from "../lib/solutions";
import { Button } from "../components/ui";

type Props = { ctx: Context; selected: string };
function Detail({ ctx, row }: { ctx: Context; row: Fact }) {
  const { frame, project, go, post, active, busy, events } = ctx;
  const [text, set] = useState("");
  const notes = events.filter((e) => e.ref === row.ref);
  return (
    <section className="cr-panel stack">
      <div className="cr-sub">
        {row.ref} · {row.source}
      </div>
      <h2>{row.name}</h2>
      <div className="cr-figures">
        {[
          ["Demanda", row.demand],
          ["Capacidade", row.capacity],
          ["Em falta", row.gap],
        ].map(([k, v]) => (
          <div key={k}>
            <small>{k}</small>
            <strong>{count(v as number | null)}</strong>
          </div>
        ))}
      </div>
      <small>
        {row.unit} · {fmtDateTime(row.measured ?? frame.at)} {row.active === false && "· Unidade pausada"}
      </small>
      {row.gap === null && (
        <p className="cr-unknown">
          Falta a {row.capacity === null ? "capacidade" : "demanda"}. Não há base para calcular o déficit.
        </p>
      )}
      <Link to={go("graph", row.ref)}>Rastrear medição no Núcleo →</Link>
      {row.twin && (
        <>
          <Link to={url(project, row.sector, row.twin)}>Ver unidade atual · v{row.version} no corte</Link>
          {active && (
            <Link to={planPath(project) + "&unidade=" + row.twin + "&versao=" + row.version}>
              Preparar ação com esta evidência <ArrowUpRight size={14} />
            </Link>
          )}
        </>
      )}
      <h3>
        <MessageSquare size={14} /> Discussão da medição · {notes.length}
      </h3>
      {notes.slice(-3).map((n) => (
        <div className="cr-note" key={n.id}>
          <small>
            {n.author} · {fmtDateTime(n.at)}
          </small>
          <div>{n.text}</div>
        </div>
      ))}
      {active && (
        <>
          <label>
            Comentário sobre {row.ref}
            <textarea
              rows={2}
              maxLength={500}
              placeholder="Registre uma divergência ou confirmação. Evite dados pessoais."
              value={text}
              onChange={(e) => set(e.target.value)}
            />
          </label>
          <Button
            disabled={!text.trim() || busy}
            onClick={async () => {
              if (await post("notes", { ref: row.ref, text })) set("");
            }}
          >
            Comentar na medição
          </Button>
        </>
      )}
    </section>
  );
}

function useObjectLink() {
  const [params, setParams] = useSearchParams();
  return (id: string) => {
    const next = new URLSearchParams(params);
    next.set("objeto", id);
    setParams(next, { replace: true, preventScrollReset: true });
  };
}

export function Board({ ctx, selected }: Props) {
  const { frame, room, events, go, project } = ctx;
  const initial =
    frame.rows.find((r) => r.ref === selected || r.key === selected) ??
    frame.rows.find((r) => r.state === "gap") ??
    frame.rows[0];
  const select = useObjectLink();
  const current = initial;
  const series = room.frames.slice(0, frame.number);
  const states = Object.keys(stateNames) as Fact["state"][];
  return (
    <>
      {room.status === "closed" && (
        <section className="cr-panel stack">
          <h3>Revisão do encerramento</h3>
          <small>
            As leituras contam confirmações para cada corte. O aceite depende de parecer humano, mesmo com
            nota máxima.
          </small>
          <div className="cr-scroll">
            <table>
              <thead>
                <tr>
                  <th>Corte</th>
                  <th>Sem dado</th>
                  <th>Déficits</th>
                  <th>Leituras</th>
                  <th>Relatórios</th>
                  <th>Aceitos</th>
                  <th>Sem parecer</th>
                </tr>
              </thead>
              <tbody>
                {room.frames.map((f) => {
                  const log = room.events.filter((e) => e.frame === f.number);
                  const reports = log.filter((e) => e.kind === "report");
                  const reviews = log.filter((e) => e.kind === "review");
                  return (
                    <tr key={f.number}>
                      <td>
                        <Link to={path("report", project, room.id, f.number)}>{f.label}</Link>
                      </td>
                      <td>{f.rows.filter((r) => r.state === "unknown").length}</td>
                      <td>{f.rows.filter((r) => r.state === "gap").length}</td>
                      <td>{log.filter((e) => e.kind === "ack").length}</td>
                      <td>{reports.length}</td>
                      <td>{reviews.filter((e) => e.decision === "accepted").length}</td>
                      <td>{reports.length - reviews.length}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </section>
      )}
      <div className="cr-metrics">
        {states.map((s) => (
          <div key={s} className={"cr-" + s}>
            <small>
              {s === "ok" ? "Serviços cobertos" : s === "gap" ? "Com déficit" : "Sem medição completa"}
            </small>
            <strong>
              {frame.rows.filter((r) => r.state === s).length} <small>/ {frame.rows.length}</small>
            </strong>
          </div>
        ))}
        <div>
          <small>Relatórios avaliados</small>
          <strong>{events.filter((e) => e.kind === "report").length}</strong>
        </div>
      </div>
      <div className="cr-grid">
        <section className="cr-panel stack">
          <h3>Capacidade por serviço</h3>
          <div className="cr-services">
            <div className="cr-columns" aria-hidden="true">
              <span>Serviço</span>
              <span>Demanda / capacidade</span>
              <span>Situação</span>
            </div>
            {frame.rows.map((r) => {
              const ratio =
                r.capacity === null || r.demand === null
                  ? null
                  : r.capacity
                    ? Math.min(100, (100 * r.demand) / r.capacity)
                    : r.demand
                      ? 100
                      : 0;
              return (
                <button
                  key={r.key}
                  className={"cr-line cr-" + r.state}
                  aria-pressed={r.key === current.key}
                  onClick={() => select(r.key)}
                >
                  <span>
                    <b>{r.name}</b>
                    <small>{r.ref}</small>
                  </span>
                  <span>
                    <small>
                      <span className="cr-field">Demanda </span>
                      {count(r.demand)} / <span className="cr-field">Capacidade </span>
                      {count(r.capacity)} {r.unit}
                    </small>
                    <span className={"cr-bar" + (ratio === null ? " cr-absent" : "")}>
                      <i style={{ width: (ratio ?? 0) + "%" }} />
                    </span>
                  </span>
                  <strong>
                    {stateNames[r.state]} {r.gap ? "· " + count(r.gap) : ""}
                  </strong>
                </button>
              );
            })}
          </div>
          <Link to={go("report")}>Conferir relatório do corte →</Link>
        </section>
        <Detail key={current.ref} ctx={ctx} row={current} />
      </div>
      <section className="cr-panel stack">
        <h3>Evolução das faltas</h3>
        <small>
          Compare cada serviço com seus próprios cortes. ND indica dado ausente. Cada número abre a medição
          daquele período.
        </small>
        <div className="cr-scroll">
          <table>
            <thead>
              <tr>
                <th>Serviço</th>
                {series.map((f) => (
                  <th key={f.number}>{f.label}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {frame.rows.map((r) => (
                <tr key={r.key}>
                  <td>
                    {r.name} · {r.unit}
                  </td>
                  {series.map((f) => {
                    const x = f.rows.find((b) => b.key === r.key)!;
                    return (
                      <td key={f.number}>
                        <Link
                          className={"cr-" + x.state}
                          to={path("graph", project, room.id, f.number, x.ref)}
                        >
                          {count(x.gap)}
                        </Link>
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </>
  );
}

export function Explorer({ ctx, selected }: Props) {
  const { room, frame, events, go } = ctx;
  const { nodes, links } = room.graphs[frame.number - 1];
  const pick = useObjectLink();
  const [filter, query] = useState("");
  const node = nodes.find((n) => n.id === selected) ?? nodes.find((n) => n.kind === "reading")!;
  const readings = links.filter((e) => e.start === node.id || e.end === node.id);
  const fact = frame.rows.find((r) => r.ref === node.id || "src-" + r.ref === node.id || r.key === node.id);
  const log = events.find((e) => "e" + e.id === node.id);
  return (
    <div className="cr-grid cr-network">
      <section className="cr-panel stack">
        <h3>Objetos do corte · {nodes.length}</h3>
        <label>
          Buscar objeto
          <input value={filter} placeholder="Tipo, código ou nome" onChange={(e) => query(e.target.value)} />
        </label>
        <div className="cr-pick">
          {nodes
            .filter((n) =>
              (room.types[n.kind] + " " + n.id + " " + n.label).toLowerCase().includes(filter.toLowerCase()),
            )
            .map((n) => (
              <button
                className="cr-choice"
                aria-pressed={n.id === node.id}
                key={n.id}
                onClick={() => pick(n.id)}
              >
                <small>{room.types[n.kind]}</small>
                {n.label}
              </button>
            ))}
        </div>
      </section>
      <section className="cr-panel stack">
        <div className="cr-sub">
          <ScanSearch size={16} /> {room.types[node.kind]} · {node.id}
        </div>
        <h2>{node.label}</h2>
        {fact && (
          <>
            <div>
              {fact.source} · {fmtDateTime(fact.measured ?? frame.at)}
            </div>
            <p>
              Demanda de {count(fact.demand)} e capacidade de {count(fact.capacity)} {fact.unit}.{" "}
              <b className={"cr-" + fact.state}>{stateNames[fact.state]}</b>
            </p>
            <Link to={go("board", fact.ref)}>Abrir {fact.ref} na Defesa →</Link>
          </>
        )}
        {log && (
          <>
            <small>
              {fmtDateTime(log.at)} · {log.author}
            </small>
            {log.text && <div>{log.text}</div>}
            {log.kind === "note" ? (
              <Link to={go("board", log.ref)}>Conferir comentário →</Link>
            ) : (
              <Link to={go("report", "e" + (log.report ?? log.id))}>Abrir relatório na IA →</Link>
            )}
          </>
        )}
        <h3>Relações · {readings.length}</h3>
        <div className="cr-edges">
          {readings.map((l) => {
            const out = l.start === node.id;
            const other = nodes.find((n) => n.id === (out ? l.end : l.start))!;
            return (
              <button key={l.start + l.verb + l.end} onClick={() => pick(other.id)}>
                <small>{out ? l.verb + " →" : "← " + l.verb}</small>
                <span>
                  <small>{room.types[other.kind]}</small>
                  {other.label}
                </span>
              </button>
            );
          })}
        </div>
        <small>
          As setas indicam a direção da relação. Selecione outro objeto para percorrer sua origem e seus
          vínculos. O escopo é esta sala do projeto.
        </small>
      </section>
    </div>
  );
}
