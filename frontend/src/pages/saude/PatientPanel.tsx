import { useEffect, useState } from "react";
import { Check, Eye, Plus, RotateCcw, X } from "lucide-react";
import { Badge, Button, ErrorBox, Loading } from "../../components/ui";
import { fmtDate, fmtDateTime } from "../../lib/format";
import { ACTION_COLORS, ACTION_LABELS, type PatientDetail, errorMessage, hospitalApi, hours, sexAge } from "../../lib/hospital";
import { useHosp } from "./Frame";

/** Painel lateral do paciente: plano de alta, pendências por equipe, identificação e histórico. */
export default function PatientPanel({ id, onClose, onChange }: { id: number; onClose: () => void; onChange: () => void }) {
  const { code, catalogs, canAct } = useHosp();
  const [p, setP] = useState<PatientDetail>();
  const [error, setError] = useState<string>();
  const [name, setName] = useState<string>();
  const [why, setWhy] = useState("");
  const [busy, setBusy] = useState(false);
  const [task, setTask] = useState({ tipo: "exame", equipe: "medica", descricao: "", responsavel: "" });

  const load = () => hospitalApi.detail(code, id).then((d) => { setP(d); setError(undefined); }).catch((e) => setError(errorMessage(e)));
  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(() => { setP(undefined); setName(undefined); load(); }, [id, code]);

  const run = async (fn: () => Promise<unknown>) => {
    setBusy(true);
    setError(undefined);
    try {
      await fn();
      await load();
      onChange();
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  };
  const plan = (body: Record<string, unknown>) => run(() => hospitalApi.plan(code, id, { ...body, version: p?.version }));

  return (
    <aside className="hosp-panel" aria-label="Paciente">
      <div className="row spread">
        <h3>{p ? `${p.initials} · ${sexAge(p)}` : "Paciente"}</h3>
        <button className="btn btn-ghost btn-sm" onClick={onClose} aria-label="Fechar"><X size={15} /></button>
      </div>
      <ErrorBox error={error} />
      {!p ? <Loading /> : (
        <>
          <div className="row wrap gap-sm">
            <Badge>{p.status_label}</Badge>
            {p.isolation && <Badge color="#aa342b">Isolamento</Badge>}
            {p.ready && <Badge color="#239260">Apto para alta há {hours(p.ready_hours)}</Badge>}
            {p.lounge && <Badge color="#2563eb">Na sala de alta</Badge>}
            {p.simulated && <Badge>Sintético</Badge>}
          </div>
          <dl className="kv small">
            <dt>Atendimento</dt><dd>{p.visit}</dd>
            <dt>Local</dt><dd>{p.unit ?? "—"}{p.bed ? ` · leito ${p.bed}` : ""}</dd>
            {p.reserved_bed && <><dt>Leito reservado</dt><dd>{p.reserved_bed}</dd></>}
            {p.needed_label && <><dt>Precisa de</dt><dd>{p.needed_label}{p.wait_hours != null ? ` · espera ${hours(p.wait_hours)}` : ""}</dd></>}
            <dt>Especialidade</dt><dd>{p.specialty || "—"}</dd>
            <dt>Nível de cuidado</dt><dd>{p.care_label || "—"}</dd>
            <dt>Internação</dt><dd>{p.admitted_at ? `${fmtDateTime(p.admitted_at)} · ${p.los_days?.toLocaleString("pt-BR")} dias` : "—"}</dd>
            <dt>Alta prevista</dt><dd className={p.overdue_discharge ? "warn" : ""}>{fmtDate(p.expected_discharge)}{p.overdue_discharge ? " (vencida)" : ""}</dd>
            <dt>Destino</dt><dd>{p.destination_label || "—"}</dd>
            <dt>Nome</dt>
            <dd>{name ?? (
              <span className="hosp-identify">
                <input value={why} onChange={(e) => setWhy(e.target.value)} placeholder="Motivo para ver o nome (registrado)" aria-label="Motivo para ver o nome" />
                <Button small disabled={why.trim().length < 10 || busy} onClick={() => run(async () => {
                  const r = await hospitalApi.identify(code, id, why);
                  setName(r.name ?? "não informado pelo prontuário");
                })}><Eye size={13} /> Ver</Button>
              </span>
            )}</dd>
          </dl>

          {canAct && p.status === "internado" && (
            <section className="stack">
              <h4>Plano de alta</h4>
              <div className="row wrap gap-sm">
                <label>Alta prevista
                  <input type="date" defaultValue={p.expected_discharge ?? ""} onBlur={(e) => e.target.value !== (p.expected_discharge ?? "") && plan({ previsao_alta: e.target.value || null })} />
                </label>
                <label>Destino
                  <select value={p.destination} onChange={(e) => plan({ destino: e.target.value })}>
                    <option value="">—</option>
                    {Object.entries(catalogs.destinations).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
                  </select>
                </label>
                <label>Nível de cuidado
                  <select value={p.care_level} onChange={(e) => plan({ nivel_cuidado: e.target.value })}>
                    {Object.entries(catalogs.care_levels).map(([k, v]) => <option key={k} value={k}>{v.label} ({v.hours} h)</option>)}
                  </select>
                </label>
              </div>
              <div className="row wrap gap-sm">
                <Button small variant={p.ready ? "default" : "primary"} disabled={busy} onClick={() => plan({ apto_alta: !p.ready })}>
                  {p.ready ? <><RotateCcw size={13} /> Desmarcar apto</> : <><Check size={13} /> Apto para alta</>}
                </Button>
                {p.ready && (
                  <Button small disabled={busy || (!p.lounge && !p.lounge_ready)} onClick={() => plan({ sala_de_alta: !p.lounge })}
                    title={p.lounge_ready || p.lounge ? "Libera o leito enquanto o paciente espera transporte, medicação ou documentos" : "Há pendências que precisam do leito"}>
                    {p.lounge ? "Tirar da sala de alta" : "Levar para a sala de alta"}
                  </Button>
                )}
                <Button small disabled={busy} onClick={() => plan({ isolamento: !p.isolation })}>{p.isolation ? "Retirar isolamento" : "Marcar isolamento"}</Button>
              </div>
            </section>
          )}

          <section className="stack">
            <h4>Pendências da alta ({p.open_tasks} abertas)</h4>
            {p.tasks.length === 0 && <p className="muted small">Nenhuma pendência.</p>}
            {p.tasks.map((t) => (
              <div key={t.id} className={`hosp-task ${t.status}`}>
                <div className="grow">
                  <strong>{t.kind_label}</strong> · {t.team_label}{t.overdue && <Badge color="#aa342b">atrasada</Badge>}
                  <div className="small">{t.description}</div>
                  <div className="muted small">{t.owner || "sem responsável"}{t.due ? ` · prazo ${fmtDateTime(t.due)}` : ""}{t.done_by ? ` · ${t.status} por ${t.done_by}` : ""}</div>
                </div>
                {canAct && (t.status === "aberta"
                  ? <Button small disabled={busy} onClick={() => run(() => hospitalApi.taskStatus(code, t.id, "concluida"))}><Check size={13} /> Feito</Button>
                  : <Button small variant="ghost" disabled={busy} onClick={() => run(() => hospitalApi.taskStatus(code, t.id, "aberta"))}>Reabrir</Button>)}
              </div>
            ))}
            {canAct && (p.status === "internado" || p.status === "aguardando_leito") && (
              <form className="stack hosp-task-form" onSubmit={(e) => {
                e.preventDefault();
                run(async () => {
                  await hospitalApi.addTask(code, id, task);
                  setTask({ ...task, descricao: "", responsavel: "" });
                });
              }}>
                <div className="row gap-sm">
                  <select value={task.tipo} onChange={(e) => setTask({ ...task, tipo: e.target.value })} aria-label="Tipo">
                    {Object.entries(catalogs.task_kinds).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
                  </select>
                  <select value={task.equipe} onChange={(e) => setTask({ ...task, equipe: e.target.value })} aria-label="Equipe">
                    {Object.entries(catalogs.teams).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
                  </select>
                </div>
                <input value={task.descricao} onChange={(e) => setTask({ ...task, descricao: e.target.value })} placeholder="O que falta para a alta" aria-label="Descrição" />
                <div className="row gap-sm">
                  <input className="grow" value={task.responsavel} onChange={(e) => setTask({ ...task, responsavel: e.target.value })} placeholder="Responsável" aria-label="Responsável" />
                  <Button small type="submit" disabled={busy || task.descricao.trim().length < 3}><Plus size={13} /> Pendência</Button>
                </div>
              </form>
            )}
          </section>

          <section className="stack">
            <h4>Histórico</h4>
            <ul className="hosp-history small">
              {[...p.events.map((e) => ({ at: e.at, text: `${e.kind} do ${e.source === "manual" ? "registro manual" : "prontuário"}${e.bed ? ` · leito ${e.bed}` : ""}${e.detail ? ` · ${e.detail}` : ""}`, color: e.status === "erro" ? "#aa342b" : "#565656" })),
                ...p.actions.map((a) => ({ at: a.at, text: `${ACTION_LABELS[a.kind] ?? a.kind} por ${a.username}${a.target ? ` · ${a.status} no ${a.target_label.toLowerCase()}` : ""}${a.note ? ` · ${a.note}` : ""}`, color: ACTION_COLORS[a.status] }))]
                .sort((a, b) => b.at.localeCompare(a.at)).slice(0, 25)
                .map((h, i) => <li key={i} style={{ borderLeftColor: h.color }}><span className="muted">{fmtDateTime(h.at)}</span> {h.text}</li>)}
            </ul>
          </section>
        </>
      )}
    </aside>
  );
}
