import { Fragment } from "react";
import { Link } from "react-router-dom";
import { AlertTriangle, ArrowRight } from "lucide-react";
import { Card, ErrorBox, Loading, Stat } from "../../components/ui";
import { useAsync } from "../../lib/hooks";
import { ALERT_COLORS, type Capacity, type Central, type Nedocs, hospitalApi, hours, pct } from "../../lib/hospital";
import HospitalFrame, { useHosp } from "./Frame";

export default function CentralPage() {
  return (
    <HospitalFrame title="Central de capacidade"
      subtitle="Ocupação, fila por leito, previsão para as próximas 24 horas, superlotação do pronto-socorro e alertas. Atualiza a cada 30 segundos.">
      <CentralBody />
    </HospitalFrame>
  );
}

function CentralBody() {
  const { code, tick } = useHosp();
  const { data, error } = useAsync(() => hospitalApi.central(code), [code, tick], 30000);
  if (error) return <ErrorBox error={error} />;
  if (!data) return <Loading />;
  const k = data.kpis;
  return (
    <>
      <div className="kpi-row">
        <Stat label="Ocupação (internação)" value={pct(k.occupancy)} hint={`${k.inpatients} internados`} accent={k.occupancy && k.occupancy > 0.9 ? "#aa342b" : undefined} />
        <Stat label="Leitos livres" value={k.free_beds} hint={`${k.cleaning} em higienização · ${k.blocked} bloqueados`} />
        <Stat label="Aguardando leito" value={k.waiting} hint={`maior espera ${hours(k.longest_wait_hours)}`} accent={k.longest_wait_hours >= 24 ? "#aa342b" : k.waiting ? "#bd6800" : undefined} />
        <Stat label="Pacientes no PS" value={k.ps_patients} />
        <Stat label="Aptos para alta" value={k.ready_for_discharge} hint={`${k.open_tasks} pendências abertas`} />
        <Stat label="Altas hoje" value={k.discharged_today} hint={`~${k.expected_discharges.toLocaleString("pt-BR")} esperadas em 24 h`} />
        <Stat label="Pedidos da regulação" value={k.regulation_pending} accent={k.regulation_pending ? "#bd6800" : undefined} />
      </div>
      <div className="grid g-main">
        <Card title="Alertas" extra={<span className="muted small">{data.alerts.length} ativos</span>}>
          {data.alerts.length === 0 ? <p className="muted">Nenhum alerta.</p> : (
            <ul className="hosp-alerts">
              {data.alerts.map((a, i) => (
                <li key={i} style={{ borderLeftColor: ALERT_COLORS[a.level] }}>
                  <AlertTriangle size={14} color={ALERT_COLORS[a.level]} aria-hidden />
                  <span className="grow">{a.text}</span>
                  <Link to={a.link} className="small">Abrir <ArrowRight size={12} /></Link>
                </li>
              ))}
            </ul>
          )}
        </Card>
        <NedocsCard n={data.nedocs} />
      </div>
      <CapacityCard rows={data.capacity} />
      <ForecastCard data={data} />
    </>
  );
}

function OccBar({ c }: { c: Capacity }) {
  const total = Math.max(1, c.total);
  const seg = (n: number, color: string, label: string) => n > 0 && (
    <span key={label} style={{ width: `${(n / total) * 100}%`, background: color }} title={`${label}: ${n}`} />
  );
  return (
    <div className="occ-bar" aria-label={`${c.occupied} ocupados, ${c.reserved} reservados, ${c.cleaning} em higienização, ${c.blocked} bloqueados, ${c.free} livres`}>
      {seg(c.occupied, "#3f3f46", "Ocupados")}
      {seg(c.reserved, "#2563eb", "Reservados")}
      {seg(c.cleaning, "#bd6800", "Em higienização")}
      {seg(c.blocked, "#a3a3a3", "Bloqueados")}
      {seg(c.free, "#239260", "Livres")}
    </div>
  );
}

function CapacityCard({ rows }: { rows: Capacity[] }) {
  return (
    <Card title="Capacidade por unidade" extra={
      <span className="legend small">
        <i style={{ background: "#3f3f46" }} /> ocupado <i style={{ background: "#2563eb" }} /> reservado
        <i style={{ background: "#bd6800" }} /> higienização <i style={{ background: "#a3a3a3" }} /> bloqueado
        <i style={{ background: "#239260" }} /> livre
      </span>}>
      <div className="table-wrap">
        <table>
          <thead><tr><th>Unidade</th><th>Tipo</th><th className="w40">Leitos</th><th>Ocupação</th><th>Livres</th><th>Aguardando este tipo</th></tr></thead>
          <tbody>
            {rows.map((c) => (
              <tr key={c.unit_id}>
                <td><strong>{c.name}</strong> <span className="muted small">{c.code}</span></td>
                <td>{c.kind_label}</td>
                <td><OccBar c={c} /><span className="muted small">{c.occupied + c.reserved}/{c.operational} em uso</span></td>
                <td>{pct(c.occupancy)}</td>
                <td>{c.free}{c.cleaning ? <span className="muted small"> +{c.cleaning} limpando</span> : null}</td>
                <td>{c.kind === "ps" || c.kind === "rpa" ? "—" : c.waiting_kind}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  );
}

function ForecastCard({ data }: { data: Central }) {
  const f = data.forecast;
  return (
    <Card title={`Previsão de leitos para ${f.hours} horas`} extra={<span className="muted small">média de internações de {f.history_days} dias</span>}>
      <div className="table-wrap">
        <table>
          <thead>
            <tr><th>Tipo</th><th>Livres + limpando</th><th>Altas esperadas</th><th>Aguardando</th><th>Pré-internações</th>
              <th>Cirurgias com destino</th><th>Internações não eletivas</th><th>Saldo</th></tr>
          </thead>
          <tbody>
            {f.kinds.map((k) => (
              <tr key={k.kind}>
                <td><strong>{k.label}</strong></td>
                <td>{k.free} + {k.cleaning}</td>
                <td title={`${k.discharges_ready} aptos para alta e ${k.discharges_expected} com alta prevista`}>
                  {k.expected_discharges.toLocaleString("pt-BR")} <span className="muted small">({k.discharges_ready} aptos, {k.discharges_expected} previstas)</span>
                </td>
                <td>{k.waiting}</td>
                <td>{k.pre_admissions}</td>
                <td>{k.surgeries}</td>
                <td title={`${k.unplanned_rate_day.toLocaleString("pt-BR")} por dia`}>{k.unplanned.toLocaleString("pt-BR")}</td>
                <td><strong className={`balance ${k.status}`}>{k.balance > 0 ? "+" : ""}{k.balance.toLocaleString("pt-BR")}</strong></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <dl className="kv small method">
        {Object.entries(f.method).map(([k, v]) => <Fragment key={k}><dt>{k}</dt><dd>{v}</dd></Fragment>)}
      </dl>
    </Card>
  );
}

const NEDOCS_COLORS = ["#239260", "#6f9b2f", "#bd9a00", "#bd6800", "#c24a1e", "#aa342b"];
const PART_LABELS: Record<string, string> = {
  pacientes: "pacientes no PS por leito do PS", internacoes: "aguardando internação por leito do hospital",
  ventiladores: "ventiladores no PS", maior_espera: "maior espera por leito", ultimo_leito: "espera do último paciente até o leito",
};

function NedocsCard({ n }: { n: Nedocs }) {
  if (!n.available) return <Card title="Superlotação do PS (NEDOCS)"><p className="muted">{n.message}</p></Card>;
  return (
    <Card title="Superlotação do PS (NEDOCS)" extra={<span className="muted small">escala usada no Lean nas Emergências</span>}>
      <div className="nedocs-head">
        <strong style={{ color: NEDOCS_COLORS[n.level - 1] }}>{Math.round(n.score)}</strong>
        <span>{n.label}</span>
      </div>
      <div className="nedocs-scale" role="img" aria-label={`Escore ${Math.round(n.score)} de 200, nível ${n.level}: ${n.label}`}>
        {n.bands.map((b) => <span key={b.level} style={{ background: NEDOCS_COLORS[b.level - 1] }} title={`${b.label} (até ${b.max ?? 200})`} />)}
        <i style={{ left: `${Math.min(100, (n.score / 200) * 100)}%` }} />
      </div>
      <dl className="kv small">
        {Object.entries(n.parts).map(([k, v]) => <Fragment key={k}><dt>{PART_LABELS[k] ?? k}</dt><dd>+{v.toLocaleString("pt-BR")}</dd></Fragment>)}
      </dl>
      <p className="muted small">Ventiladores e espera do último paciente vêm dos parâmetros do hospital; o restante vem do censo.</p>
    </Card>
  );
}
