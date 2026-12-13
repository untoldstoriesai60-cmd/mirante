import { useState } from "react";
import { Badge, Card, ErrorBox, Loading, Stat } from "../../components/ui";
import { fmtDate } from "../../lib/format";
import { useAsync } from "../../lib/hooks";
import { hospitalApi, hours, sexAge } from "../../lib/hospital";
import HospitalFrame, { useHosp } from "./Frame";
import PatientPanel from "./PatientPanel";

export default function DischargesPage() {
  return (
    <HospitalFrame title="Altas"
      subtitle="Quem está apto ou com alta prevista, o que ainda segura cada alta e com qual equipe. Pendências de transporte, medicação, documentos ou família podem esperar na sala de alta, com o leito liberado.">
      <DischargesBody />
    </HospitalFrame>
  );
}

const FILTERS = [
  { key: "todos", label: "Todos" },
  { key: "aptos", label: "Aptos" },
  { key: "sala", label: "Podem ir para a sala de alta" },
  { key: "pendencias", label: "Com pendências" },
  { key: "vencidas", label: "Alta prevista vencida" },
];

function DischargesBody() {
  const { code, tick } = useHosp();
  const { data, error, reload } = useAsync(() => hospitalApi.discharges(code), [code, tick], 30000);
  const [open, setOpen] = useState<number>();
  const [filter, setFilter] = useState("todos");
  const [team, setTeam] = useState("");
  if (error) return <ErrorBox error={error} />;
  if (!data) return <Loading />;
  const s = data.summary;
  const rows = data.patients.filter((p) => {
    if (team && !p.tasks.some((t) => t.status === "aberta" && t.team === team)) return false;
    switch (filter) {
      case "aptos": return p.ready;
      case "sala": return p.lounge_ready && !p.lounge;
      case "pendencias": return p.open_tasks > 0;
      case "vencidas": return p.overdue_discharge;
      default: return true;
    }
  });
  return (
    <div className={open ? "hosp-with-panel" : ""}>
      <div className="stack">
        <div className="kpi-row">
          <Stat label="Aptos para alta" value={s.ready} />
          <Stat label="Na sala de alta" value={s.lounge} />
          <Stat label="Podem ir para a sala de alta" value={s.lounge_ready} hint="só pendências que não precisam do leito" />
          <Stat label="Previstas para hoje" value={s.expected_today} />
          <Stat label="Previsão vencida" value={s.overdue} accent={s.overdue ? "#bd6800" : undefined} />
          <Stat label="Altas hoje" value={s.discharged_today} hint={`${s.before_noon} antes do meio-dia`} />
        </div>
        <Card title="O que segura as altas, por equipe">
          <div className="row wrap gap-sm">
            <button className={`chip ${team === "" ? "on" : ""}`} onClick={() => setTeam("")}>Todas</button>
            {data.teams.map((t) => (
              <button key={t.team} className={`chip ${team === t.team ? "on" : ""}`} onClick={() => setTeam(t.team)}>
                {t.label}: {t.open}{t.overdue ? <span className="warn"> ({t.overdue} atrasadas)</span> : null}
              </button>
            ))}
          </div>
        </Card>
        <Card title={`Pacientes (${rows.length})`} extra={
          <div className="row wrap gap-sm">
            {FILTERS.map((f) => <button key={f.key} className={`chip ${filter === f.key ? "on" : ""}`} onClick={() => setFilter(f.key)}>{f.label}</button>)}
          </div>}>
          <div className="table-wrap">
            <table>
              <thead><tr><th>Paciente</th><th>Leito</th><th>Internado</th><th>Alta prevista</th><th>Situação</th><th>Destino</th><th>Pendências abertas</th></tr></thead>
              <tbody>
                {rows.map((p) => (
                  <tr key={p.id} onClick={() => setOpen(p.id)} className="clickable">
                    <td><button className="linklike">{p.initials}</button> <span className="muted small">{sexAge(p)}</span></td>
                    <td>{p.unit} · {p.bed}</td>
                    <td>{p.los_days?.toLocaleString("pt-BR")} d</td>
                    <td className={p.overdue_discharge ? "warn" : ""}>{fmtDate(p.expected_discharge)}</td>
                    <td>
                      {p.lounge ? <Badge color="#2563eb">sala de alta</Badge> : p.ready ? <Badge color="#239260">apto há {hours(p.ready_hours)}</Badge> : <span className="muted">em tratamento</span>}
                    </td>
                    <td>{p.destination_label || "—"}</td>
                    <td>
                      {p.tasks.filter((t) => t.status === "aberta").map((t) => (
                        <Badge key={t.id} color={t.overdue ? "#aa342b" : t.lounge_ok ? "#2563eb" : "#bd6800"}>{t.kind_label} · {t.team_label}</Badge>
                      ))}
                      {p.open_tasks === 0 && <span className="muted">nenhuma</span>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      </div>
      {open && <PatientPanel id={open} onClose={() => setOpen(undefined)} onChange={reload} />}
    </div>
  );
}
