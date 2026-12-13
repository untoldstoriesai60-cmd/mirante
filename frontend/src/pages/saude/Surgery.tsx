import { useEffect, useMemo, useState } from "react";
import { CalendarCheck, Phone, UserMinus } from "lucide-react";
import { Badge, Button, Card, Empty, ErrorBox, Loading, Stat } from "../../components/ui";
import { fmtDate } from "../../lib/format";
import { useAsync } from "../../lib/hooks";
import { type SurgeryCase, type SurgerySession, errorMessage, hospitalApi, pct } from "../../lib/hospital";
import HospitalFrame, { useHosp } from "./Frame";

export default function SurgeryPage() {
  const [tab, setTab] = useState<"agenda" | "fila">("agenda");
  return (
    <HospitalFrame title="Centro cirúrgico"
      subtitle="Fila de cirurgia eletiva com prazos por prioridade e validação, agenda das salas com a revisão 6-4-2 e preenchimento assistido do tempo livre.">
      <div className="tabs" role="tablist">
        <button className={`tab ${tab === "agenda" ? "active" : ""}`} onClick={() => setTab("agenda")} role="tab" aria-selected={tab === "agenda"}>Agenda das salas</button>
        <button className={`tab ${tab === "fila" ? "active" : ""}`} onClick={() => setTab("fila")} role="tab" aria-selected={tab === "fila"}>Fila de espera</button>
      </div>
      {tab === "agenda" ? <Agenda /> : <Queue />}
    </HospitalFrame>
  );
}

function Agenda() {
  const { code, tick } = useHosp();
  const { data, error, reload } = useAsync(() => hospitalApi.sessions(code, 42), [code, tick]);
  const [sel, setSel] = useState<SurgerySession>();
  const [onlyFlag, setOnlyFlag] = useState(false);
  const byDay = useMemo(() => {
    const out = new Map<string, SurgerySession[]>();
    for (const s of data?.sessions ?? []) {
      if (onlyFlag && !s.flag) continue;
      out.set(s.day, [...(out.get(s.day) ?? []), s]);
    }
    return out;
  }, [data, onlyFlag]);
  if (error) return <ErrorBox error={error} />;
  if (!data) return <Loading />;
  const flagged = data.sessions.filter((s) => s.flag).length;
  return (
    <div className="grid alloc-grid">
      <div className="stack">
        {data.icu_risks.map((r) => (
          <div key={r.day} className="hosp-note warn small">{r.icu_cases} cirurgia(s) com UTI em {fmtDate(r.day)} e {r.icu_free_now} leito(s) de UTI disponíveis agora.</div>
        ))}
        <div className="row spread">
          <span className="small muted">Metas de ocupação: {Object.entries(data.goals).map(([d, g]) => `${pct(g)} até ${Number(d) / 7} semanas`).join(" · ")}. Intervalo de {data.turnover_minutes} min entre cirurgias.</span>
          <label className="inline"><input type="checkbox" checked={onlyFlag} onChange={(e) => setOnlyFlag(e.target.checked)} /> Só abaixo da meta ({flagged})</label>
        </div>
        {[...byDay.entries()].map(([day, list]) => (
          <Card key={day} title={new Date(day + "T12:00:00").toLocaleDateString("pt-BR", { weekday: "long", day: "2-digit", month: "2-digit" })}
            extra={<span className="muted small">{list[0].days_ahead === 0 ? "hoje" : list[0].days_ahead === 1 ? "amanhã" : `em ${list[0].days_ahead} dias`}</span>}>
            <div className="sess-grid">
              {list.map((s) => (
                <button key={s.id} className={`sess ${sel?.id === s.id ? "on" : ""} ${s.flag ? "low" : ""}`} onClick={() => setSel(s)}>
                  <div className="row spread"><strong>{s.room}</strong><span className="small">{pct(s.utilization)}</span></div>
                  <div className="small">{s.specialty}</div>
                  <div className="bar"><span style={{ width: `${Math.min(100, s.utilization * 100)}%`, background: s.flag ? "#bd6800" : "#3f3f46" }} /></div>
                  <div className="muted small">{s.cases.length} casos · {s.free_minutes} min livres{s.icu_cases ? ` · ${s.icu_cases} UTI` : ""}</div>
                </button>
              ))}
            </div>
          </Card>
        ))}
      </div>
      <div>{sel ? <SessionPanel key={sel.id} s={sel} onChange={() => { setSel(undefined); reload(); }} /> : <Empty>Escolha uma sala para ver os casos e as sugestões para o tempo livre.</Empty>}</div>
    </div>
  );
}

function SessionPanel({ s, onChange }: { s: SurgerySession; onChange: () => void }) {
  const { code, canAct } = useHosp();
  const [sug, setSug] = useState<Awaited<ReturnType<typeof hospitalApi.sessionSuggestions>>>();
  const [pick, setPick] = useState<Set<number>>(new Set());
  const [error, setError] = useState<string>();
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    hospitalApi.sessionSuggestions(code, s.id).then((r) => { setSug(r); setPick(new Set(r.suggested.map((c) => c.id))); })
      .catch((e) => setError(errorMessage(e)));
  }, [code, s.id]);
  const run = async (fn: () => Promise<unknown>) => {
    setBusy(true);
    setError(undefined);
    try {
      await fn();
      onChange();
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  };
  return (
    <Card title={`${s.room} · ${fmtDate(s.day)} · ${s.specialty}`} extra={<span className="small">{s.used_minutes}/{s.minutes} min</span>}>
      <ErrorBox error={error} />
      {s.flag && <p className="small warn">{s.flag}</p>}
      <h4>Agendados</h4>
      {s.cases.length === 0 ? <p className="muted small">Nenhum caso.</p> : (
        <ol className="small">
          {s.cases.map((c) => (
            <li key={c.id}>{c.initials} · {c.procedure} · {c.minutes} min · P{c.priority}{c.needs_icu ? " · UTI" : ""}
              {canAct && c.status === "agendado" && (
                <button className="linklike case-action" disabled={busy} onClick={() => {
                  const motivo = window.prompt("Motivo para desmarcar");
                  if (motivo) run(() => hospitalApi.unschedule(code, c.id, motivo));
                }}>desmarcar</button>
              )}
            </li>
          ))}
        </ol>
      )}
      <h4>Sugestões para o tempo livre</h4>
      {!sug ? <Loading /> : (
        <>
          <p className="muted small">{sug.rule}. Restam {sug.free_minutes_before} min.</p>
          {sug.suggested.length === 0 ? <p className="muted small">Nenhum caso apto que caiba.</p> : (
            <ul className="suggest-list">
              {sug.suggested.map((c) => (
                <li key={c.id} className={pick.has(c.id) ? "on" : ""}>
                  <label className="inline">
                    <input type="checkbox" checked={pick.has(c.id)} onChange={(e) => {
                      const next = new Set(pick);
                      if (e.target.checked) next.add(c.id); else next.delete(c.id);
                      setPick(next);
                    }} />
                    <span className="grow"><strong>{c.initials}</strong> · {c.procedure} · {c.minutes} min
                      <div className="muted small">{c.reasons?.join(" · ")}</div></span>
                    <Badge color={c.flags.includes("prazo vencido") ? "#aa342b" : undefined}>P{c.priority}</Badge>
                  </label>
                </li>
              ))}
            </ul>
          )}
          {canAct && sug.suggested.length > 0 && (
            <Button variant="primary" disabled={busy || pick.size === 0} onClick={() => run(() => hospitalApi.schedule(code, s.id, [...pick]))}>
              <CalendarCheck size={14} /> Agendar {pick.size} caso(s)
            </Button>
          )}
          {sug.skipped.length > 0 && (
            <details className="small" style={{ marginTop: 10 }}>
              <summary>Fora da sugestão ({sug.skipped.length})</summary>
              <ul>{sug.skipped.map((c) => <li key={c.id}>{c.initials} · {c.procedure}: {c.reason}</li>)}</ul>
            </details>
          )}
          <p className="muted small">O agendamento fica pendente até ser lançado na agenda cirúrgica do hospital.</p>
        </>
      )}
    </Card>
  );
}

function Queue() {
  const { code, tick, canAct } = useHosp();
  const { data, error, reload } = useAsync(() => hospitalApi.queue(code), [code, tick]);
  const [spec, setSpec] = useState("");
  const [flag, setFlag] = useState("");
  const [fail, setFail] = useState<string>();
  if (error) return <ErrorBox error={error} />;
  if (!data) return <Loading />;
  const rows = data.cases.filter((c) => (!spec || c.specialty === spec) && (!flag || c.flags.includes(flag)));
  const act = async (c: SurgeryCase, body: Record<string, unknown>) => {
    setFail(undefined);
    try {
      await hospitalApi.validate(code, c.id, { ...body, version: c.version });
      reload();
    } catch (e) {
      setFail(errorMessage(e));
    }
  };
  return (
    <div className="stack">
      <div className="kpi-row">
        <Stat label="Na fila" value={data.total} />
        <Stat label="Com prazo vencido" value={data.breached} accent={data.breached ? "#aa342b" : undefined}
          hint={`prazos: ${Object.entries(data.targets).map(([p, d]) => `P${p} ${d} d`).join(", ")}`} />
        <Stat label="Contato a validar" value={data.to_validate} hint="sem contato há mais de 90 dias" />
      </div>
      <Card title="Por especialidade">
        <div className="table-wrap">
          <table>
            <thead><tr><th>Especialidade</th><th>Na fila</th><th>Prazo vencido</th><th>Validar contato</th></tr></thead>
            <tbody>{data.by_specialty.map((b) => (
              <tr key={b.specialty} className="clickable" onClick={() => setSpec(spec === b.specialty ? "" : b.specialty)}>
                <td>{spec === b.specialty ? <strong>{b.specialty}</strong> : b.specialty}</td><td>{b.total}</td><td>{b.vencidos}</td><td>{b.validar}</td>
              </tr>))}</tbody>
          </table>
        </div>
      </Card>
      <ErrorBox error={fail} />
      <Card title={`Casos (${rows.length})`} extra={
        <select value={flag} onChange={(e) => setFlag(e.target.value)} aria-label="Filtro">
          <option value="">Todos</option>
          {["prazo vencido", "prazo perto de vencer", "validar contato", "pré-operatório pendente", "precisa de UTI"].map((f) => <option key={f} value={f}>{f}</option>)}
        </select>}>
        <div className="table-wrap" style={{ maxHeight: 560 }}>
          <table>
            <thead><tr><th>Prioridade</th><th>Paciente</th><th>Procedimento</th><th>Espera</th><th>Pré-operatório</th><th>Sinais</th>{canAct && <th>Validação</th>}</tr></thead>
            <tbody>
              {rows.slice(0, 300).map((c) => (
                <tr key={c.id}>
                  <td><Badge color={c.priority === 1 ? "#aa342b" : c.priority === 2 ? "#bd6800" : undefined}>P{c.priority}</Badge></td>
                  <td>{c.initials} <span className="muted small">{c.sex} · {c.age} a</span></td>
                  <td>{c.procedure}<div className="muted small">{c.specialty} · {c.minutes} min</div></td>
                  <td><span className={c.breach_ratio > 1 ? "warn" : ""}>{c.waited_days} d</span> <span className="muted small">de {c.target_days}</span>
                    <div className="bar"><span style={{ width: `${Math.min(100, c.breach_ratio * 100)}%`, background: c.breach_ratio > 1 ? "#aa342b" : c.breach_ratio > 0.8 ? "#bd6800" : "#3f3f46" }} /></div></td>
                  <td>{canAct ? (
                    <select value={c.preop} onChange={(e) => act(c, { preop: e.target.value })} aria-label="Pré-operatório">
                      <option value="pendente">pendente</option><option value="apto">apto</option><option value="inapto">inapto</option>
                    </select>) : c.preop}</td>
                  <td className="small">{c.flags.filter((f) => !f.startsWith("pré-operatório")).join(", ") || "—"}</td>
                  {canAct && (
                    <td className="row gap-sm">
                      <Button small title="Contato feito hoje" onClick={() => act(c, { contato: true })}><Phone size={12} /></Button>
                      <Button small title="Retirar da fila" onClick={() => {
                        const motivo = window.prompt("Motivo da retirada (por exemplo: operado em outro serviço, desistência)");
                        if (motivo) act(c, { retirar: true, motivo });
                      }}><UserMinus size={12} /></Button>
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {rows.length > 300 && <p className="muted small">Mostrando 300 de {rows.length}. Filtre por especialidade ou sinal.</p>}
        <p className="muted small">Validações e retiradas vão para o registro de mudanças, para a equipe de qualidade de dados lançar no sistema de origem.</p>
      </Card>
    </div>
  );
}
