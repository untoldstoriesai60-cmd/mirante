import { useMemo, useState } from "react";
import { Ban, Brush, CheckCircle2, ShieldAlert } from "lucide-react";
import { Badge, Button, Card, ErrorBox, Loading } from "../../components/ui";
import { fmtDate } from "../../lib/format";
import { useAsync } from "../../lib/hooks";
import { type Bed, type BoardUnit, STATUS_COLORS, errorMessage, hospitalApi, hours, sexAge } from "../../lib/hospital";
import HospitalFrame, { useHosp } from "./Frame";
import PatientPanel from "./PatientPanel";

export default function BedsPage() {
  return (
    <HospitalFrame title="Mapa de leitos"
      subtitle="Cada leito com quem está nele, há quanto tempo, previsão de alta e pendências. A ocupação vem do prontuário; reserva, higienização e bloqueio são operados aqui.">
      <BedsBody />
    </HospitalFrame>
  );
}

const FILTERS = [
  { key: "todos", label: "Todos" },
  { key: "livre", label: "Livres" },
  { key: "higienizacao", label: "Em higienização" },
  { key: "reservado", label: "Reservados" },
  { key: "apto", label: "Aptos para alta" },
  { key: "vencida", label: "Alta prevista vencida" },
  { key: "isolamento", label: "Isolamento" },
];

function BedsBody() {
  const { code, tick, canAct } = useHosp();
  const { data, error, reload } = useAsync(() => hospitalApi.board(code), [code, tick], 30000);
  const [filter, setFilter] = useState("todos");
  const [kind, setKind] = useState("");
  const [open, setOpen] = useState<number>();
  const [bed, setBed] = useState<Bed>();
  const [fail, setFail] = useState<string>();
  const [reason, setReason] = useState("");

  const units = useMemo(() => (data?.units ?? []).filter((u) => !kind || u.kind === kind), [data, kind]);
  const match = (b: Bed) => {
    switch (filter) {
      case "livre": case "higienizacao": case "reservado": return b.status === filter;
      case "apto": return !!b.patient?.ready;
      case "vencida": return !!b.patient?.overdue_discharge;
      case "isolamento": return b.isolation || !!b.patient?.isolation;
      default: return true;
    }
  };
  const op = async (b: Bed, operacao: string) => {
    setFail(undefined);
    try {
      await hospitalApi.bedOp(code, b.id, { operacao, motivo: reason, version: b.version });
      setBed(undefined);
      setReason("");
      reload();
    } catch (e) {
      setFail(errorMessage(e));
    }
  };

  if (error) return <ErrorBox error={error} />;
  if (!data) return <Loading />;
  const kinds = [...new Set(data.units.map((u) => u.kind))];
  return (
    <div className={open ? "hosp-with-panel" : ""}>
      <div className="stack">
        <div className="row wrap gap-sm hosp-filters">
          {FILTERS.map((f) => (
            <button key={f.key} className={`chip ${filter === f.key ? "on" : ""}`} onClick={() => setFilter(f.key)}>{f.label}</button>
          ))}
          <select value={kind} onChange={(e) => setKind(e.target.value)} aria-label="Tipo de unidade">
            <option value="">Todas as unidades</option>
            {kinds.map((k) => <option key={k} value={k}>{data.units.find((u) => u.kind === k)?.kind_label}</option>)}
          </select>
          <span className="legend small">
            {Object.entries(STATUS_COLORS).map(([k, c]) => <span key={k}><i style={{ background: c }} /> {k === "higienizacao" ? "higienização" : k}</span>)}
          </span>
        </div>
        <ErrorBox error={fail} />
        {units.map((u) => <UnitBoard key={u.unit_id} unit={u} match={match} onPatient={setOpen} onBed={(b) => { setBed(b); setFail(undefined); }} />)}
      </div>
      {open && <PatientPanel id={open} onClose={() => setOpen(undefined)} onChange={reload} />}
      {bed && canAct && (
        <div className="hosp-dialog" role="dialog" aria-label={`Leito ${bed.code}`}>
          <Card title={`Leito ${bed.code}`} extra={<button className="btn btn-ghost btn-sm" onClick={() => setBed(undefined)}>Fechar</button>}>
            <p className="small">{bed.status_label} há {hours(bed.since_hours)}{bed.note ? ` · ${bed.note}` : ""}</p>
            <div className="stack">
              {bed.status === "higienizacao" && <Button variant="primary" onClick={() => op(bed, "liberar")}><CheckCircle2 size={14} /> Higienização concluída</Button>}
              {bed.status === "livre" && <Button onClick={() => op(bed, "higienizar")}><Brush size={14} /> Enviar para higienização</Button>}
              {(bed.status === "livre" || bed.status === "higienizacao") && (
                <div className="row gap-sm">
                  <input className="grow" value={reason} onChange={(e) => setReason(e.target.value)} placeholder="Motivo do bloqueio" aria-label="Motivo do bloqueio" />
                  <Button variant="danger" disabled={reason.trim().length < 5} onClick={() => op(bed, "bloquear")}><Ban size={14} /> Bloquear</Button>
                </div>
              )}
              {bed.status === "bloqueado" && <Button onClick={() => op(bed, "desbloquear")}>Desbloquear</Button>}
              {bed.status === "reservado" && <p className="muted small">Reserva para {bed.reserved_for?.initials}. Cancele pela tela de alocação.</p>}
            </div>
          </Card>
        </div>
      )}
    </div>
  );
}

function UnitBoard({ unit, match, onPatient, onBed }: {
  unit: BoardUnit; match: (b: Bed) => boolean; onPatient: (id: number) => void; onBed: (b: Bed) => void;
}) {
  const beds = unit.beds.filter(match);
  if (!beds.length && !unit.without_bed.length) return null;
  const used = unit.beds.filter((b) => b.status === "ocupado" || b.status === "reservado").length;
  return (
    <Card title={<>{unit.name} <span className="muted small">{unit.kind_label}{unit.specialty ? ` · ${unit.specialty}` : ""}</span></>}
      extra={<span className="small">{used}/{unit.beds.filter((b) => b.status !== "bloqueado").length} em uso</span>}>
      <div className="bed-grid">
        {beds.map((b) => <BedTile key={b.id} b={b} onPatient={onPatient} onBed={onBed} />)}
      </div>
      {unit.without_bed.length > 0 && (
        <div className="without-bed small">
          <strong>Sem leito ({unit.without_bed.length}):</strong>{" "}
          {unit.without_bed.map((p) => (
            <button key={p.id} className="linklike" onClick={() => onPatient(p.id)}>{p.initials} {sexAge(p)}{p.status === "aguardando_leito" ? " · aguarda leito" : ""}</button>
          ))}
        </div>
      )}
    </Card>
  );
}

function BedTile({ b, onPatient, onBed }: { b: Bed; onPatient: (id: number) => void; onBed: (b: Bed) => void }) {
  const p = b.patient;
  const click = () => (p ? onPatient(p.id) : onBed(b));
  return (
    <button className={`bed-tile ${b.status}`} style={{ borderLeftColor: STATUS_COLORS[b.status] }} onClick={click}
      aria-label={`Leito ${b.code}, ${b.status_label}${p ? `, ${p.initials}` : ""}`}>
      <div className="row spread">
        <strong>{b.code}</strong>
        <span className="row gap-sm">
          {b.isolation && <span title="Leito de isolamento"><ShieldAlert size={12} /></span>}
          {!b.sus && <Badge>Saúde suplementar</Badge>}
        </span>
      </div>
      {p ? (
        <>
          <div className="bed-who">{p.initials} <span className="muted">{sexAge(p)}</span></div>
          <div className="muted small">{p.status === "aguardando_leito" ? `aguarda ${p.needed_label.toLowerCase()} há ${hours(p.wait_hours)}` : p.los_days != null ? `${p.los_days.toLocaleString("pt-BR")} d internado` : p.status_label}</div>
          <div className="bed-flags">
            {p.ready && <Badge color="#239260">apto</Badge>}
            {p.lounge && <Badge color="#2563eb">sala de alta</Badge>}
            {p.overdue_discharge && <Badge color="#aa342b">alta vencida</Badge>}
            {!p.ready && p.expected_discharge && !p.overdue_discharge && <span className="small muted">alta {fmtDate(p.expected_discharge).slice(0, 5)}</span>}
            {p.open_tasks > 0 && <Badge color="#bd6800">{p.open_tasks} pend.</Badge>}
            {p.isolation && <Badge color="#aa342b">isol.</Badge>}
          </div>
        </>
      ) : (
        <div className="muted small">
          {b.status_label}{b.status !== "livre" ? ` · ${hours(b.since_hours)}` : ""}
          {b.reserved_for && <div>para {b.reserved_for.initials}{b.reserved_for.kind === "regulacao" ? " (regulação)" : ""}</div>}
          {b.note && <div>{b.note}</div>}
        </div>
      )}
    </button>
  );
}
