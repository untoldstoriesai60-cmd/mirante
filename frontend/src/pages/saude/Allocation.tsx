import { useEffect, useState } from "react";
import { Ambulance, BedDouble, Check, X } from "lucide-react";
import { Badge, Button, Card, Empty, ErrorBox, Loading } from "../../components/ui";
import { fmtDateTime } from "../../lib/format";
import { useAsync } from "../../lib/hooks";
import { type BedRequest, type Patient, type Suggestion, errorMessage, hospitalApi, hours, sexAge } from "../../lib/hospital";
import HospitalFrame, { useHosp } from "./Frame";
import PatientPanel from "./PatientPanel";

export default function AllocationPage() {
  return (
    <HospitalFrame title="Alocação e regulação"
      subtitle="Quem espera leito no PS, na recuperação pós-anestésica e na fila da central de regulação. As sugestões mostram por que cada leito serve; a decisão é da equipe.">
      <AllocationBody />
    </HospitalFrame>
  );
}

type Selected = { kind: "patient"; item: Patient } | { kind: "request"; item: BedRequest };

const ORIGIN: Record<string, string> = { ps: "PS", rpa: "Recuperação pós-anestésica", eletiva: "Eletiva", regulacao: "Regulação", transferencia: "Transferência" };

function AllocationBody() {
  const { code, tick } = useHosp();
  const { data, error, reload } = useAsync(() => hospitalApi.waiting(code), [code, tick], 30000);
  const [sel, setSel] = useState<Selected>();
  const [open, setOpen] = useState<number>();
  if (error) return <ErrorBox error={error} />;
  if (!data) return <Loading />;
  const waiting = data.patients.filter((p) => p.status === "aguardando_leito");
  const pre = data.patients.filter((p) => p.status === "pre_internacao");
  const pending = data.requests.filter((r) => r.status === "pendente");
  const decided = data.requests.filter((r) => r.status !== "pendente");
  const isSel = (kind: string, id: number) => sel?.kind === kind && sel.item.id === id;
  return (
    <div className={open ? "hosp-with-panel" : ""}>
      <div className="grid alloc-grid">
        <div className="stack">
          <Card title={<><BedDouble size={15} /> Aguardando leito ({waiting.length})</>}>
            {waiting.length === 0 ? <p className="muted">Ninguém aguardando.</p> : (
              <div className="table-wrap">
                <table>
                  <thead><tr><th>Paciente</th><th>Onde está</th><th>Precisa de</th><th>Espera</th><th>Reserva</th><th /></tr></thead>
                  <tbody>
                    {waiting.map((p) => (
                      <tr key={p.id} className={isSel("patient", p.id) ? "selected" : ""}>
                        <td><button className="linklike" onClick={() => setOpen(p.id)}>{p.initials}</button> <span className="muted small">{sexAge(p)}</span>
                          {p.isolation && <> <Badge color="#aa342b">isolamento</Badge></>}</td>
                        <td>{p.bed ?? "—"}<span className="muted small">{p.unit ?? ORIGIN[p.origin] ?? p.origin}</span></td>
                        <td>{p.needed_label || "—"}{p.specialty ? <span className="muted small"> · {p.specialty}</span> : null}</td>
                        <td><WaitBadge h={p.wait_hours} /></td>
                        <td>{p.reserved_bed ? <Badge color="#2563eb">{p.reserved_bed}</Badge> : "—"}</td>
                        <td><Button small onClick={() => setSel({ kind: "patient", item: p })}>Leitos</Button></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Card>
          <Card title={<><Ambulance size={15} /> Pedidos da central de regulação ({pending.length} pendentes)</>}>
            {data.requests.length === 0 ? <p className="muted">Nenhum pedido.</p> : (
              <div className="table-wrap">
                <table>
                  <thead><tr><th>Prioridade</th><th>Origem</th><th>Paciente</th><th>Leito</th><th>Resumo</th><th>Espera</th><th /></tr></thead>
                  <tbody>
                    {[...pending, ...decided].map((r) => (
                      <tr key={r.id} className={isSel("request", r.id) ? "selected" : ""}>
                        <td><Badge color={r.priority === 1 ? "#aa342b" : r.priority === 2 ? "#bd6800" : undefined}>P{r.priority}</Badge></td>
                        <td>{r.origin}<div className="muted small">{r.protocol}</div></td>
                        <td>{r.initials} <span className="muted small">{sexAge(r)}</span>{r.isolation && <> <Badge color="#aa342b">isolamento</Badge></>}</td>
                        <td>{r.needed_label}</td>
                        <td className="small">{r.summary}</td>
                        <td>{r.status === "pendente" ? <WaitBadge h={r.wait_hours} limit={1} /> : <Badge>{r.status}{r.bed ? ` · ${r.bed}` : ""}</Badge>}</td>
                        <td>{r.status === "pendente" && <Button small onClick={() => setSel({ kind: "request", item: r })}>Decidir</Button>}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Card>
          {pre.length > 0 && (
            <Card title={`Pré-internações eletivas (${pre.length})`}>
              <ul className="list small">
                {pre.map((p) => <li key={p.id} className="list-item"><span>{p.initials} {sexAge(p)} · {p.specialty}</span><span className="muted">{p.needed_label} · desde {fmtDateTime(p.requested_at)}</span></li>)}
              </ul>
            </Card>
          )}
        </div>
        <div>
          {sel ? <Decision key={`${sel.kind}${sel.item.id}`} sel={sel} onDone={() => { setSel(undefined); reload(); }} />
            : <Empty>Escolha um paciente ou um pedido para ver os leitos compatíveis.</Empty>}
        </div>
      </div>
      {open && <PatientPanel id={open} onClose={() => setOpen(undefined)} onChange={reload} />}
    </div>
  );
}

function WaitBadge({ h, limit = 4 }: { h: number | null; limit?: number }) {
  if (h == null) return <>—</>;
  const color = h >= 24 ? "#aa342b" : h >= limit ? "#bd6800" : undefined;
  return <Badge color={color}>{hours(h)}{h >= 24 ? " · acima de 24 h" : ""}</Badge>;
}

function Decision({ sel, onDone }: { sel: Selected; onDone: () => void }) {
  const { code, canAct, hospital } = useHosp();
  const [items, setItems] = useState<Suggestion[]>();
  const [rules, setRules] = useState<string[]>([]);
  const [error, setError] = useState<string>();
  const [bed, setBed] = useState("");
  const [force, setForce] = useState(false);
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    const ref = sel.kind === "patient" ? { internacao: sel.item.id } : { pedido: sel.item.id };
    hospitalApi.suggestions(code, ref).then((r) => { setItems(r.suggestions); setRules(r.rules); }).catch((e) => setError(errorMessage(e)));
  }, [code, sel]);

  const act = async (fn: () => Promise<unknown>) => {
    setBusy(true);
    setError(undefined);
    try {
      await fn();
      onDone();
    } catch (e) {
      const msg = errorMessage(e);
      setError(msg);
      if (msg.startsWith("Leito incompatível")) setForce(true);
    } finally {
      setBusy(false);
    }
  };
  const target = sel.item;
  const free = items?.filter((s) => s.status === "livre") ?? [];
  const reserve = () => act(() => sel.kind === "patient"
    ? hospitalApi.reserve(code, { internacao: target.id, leito: bed, forcar: force, justificativa: note })
    : hospitalApi.decide(code, target.id, { aceitar: true, leito: bed, forcar: force, motivo: note, version: target.version }));

  return (
    <Card title={sel.kind === "patient" ? `Leito para ${target.initials}` : `Pedido ${(target as BedRequest).protocol || target.id}`}
      extra={<span className="muted small">{sexAge(target)} · {"needed_label" in target ? target.needed_label : ""}</span>}>
      <ErrorBox error={error} />
      {!items ? <Loading /> : items.length === 0 ? <p className="muted">Nenhum leito compatível livre ou em higienização agora.</p> : (
        <ul className="suggest-list">
          {items.map((s) => (
            <li key={s.bed_id} className={bed === s.bed_id ? "on" : ""}>
              <label className="inline">
                <input type="radio" name="leito" value={s.bed_id} checked={bed === s.bed_id} disabled={s.status !== "livre"} onChange={() => setBed(s.bed_id)} />
                <span className="grow">
                  <strong>{s.bed}</strong> · {s.unit}{s.isolation ? " · isolamento" : ""}
                  <div className="muted small">{s.reasons.join(" · ")}</div>
                  {s.warnings.length > 0 && <div className="small warn">{s.warnings.join(" · ")}</div>}
                </span>
                <span className="small muted">{s.status === "livre" ? `pontuação ${s.score.toLocaleString("pt-BR")}` : "aguarde a limpeza"}</span>
              </label>
            </li>
          ))}
        </ul>
      )}
      {canAct && (
        <div className="stack" style={{ marginTop: 12 }}>
          {force && (
            <label>Justificativa para alocar fora das regras (mínimo de 15 caracteres)
              <input value={note} onChange={(e) => setNote(e.target.value)} />
            </label>
          )}
          <div className="row wrap gap-sm">
            <Button variant="primary" disabled={!bed || busy || !free.length} onClick={reserve}>
              <Check size={14} /> {sel.kind === "patient" ? (hospital.mode === "integrado" ? "Reservar leito" : "Internar no leito") : "Aceitar e reservar"}
            </Button>
            {sel.kind === "patient" && sel.item.reserved_bed && (
              <Button disabled={busy} onClick={() => act(() => hospitalApi.cancelReservation(code, target.id))}>Cancelar reserva de {sel.item.reserved_bed}</Button>
            )}
          </div>
          {sel.kind === "request" && (
            <div className="row gap-sm">
              <input className="grow" value={note} onChange={(e) => setNote(e.target.value)} placeholder="Motivo da recusa, para a central" aria-label="Motivo da recusa" />
              <Button variant="danger" disabled={busy || note.trim().length < 10}
                onClick={() => act(() => hospitalApi.decide(code, target.id, { aceitar: false, motivo: note, version: target.version }))}>
                <X size={14} /> Recusar
              </Button>
            </div>
          )}
          {hospital.mode === "integrado" && (
            <p className="muted small">Hospital integrado: a reserva fica pendente até o prontuário registrar a internação ou a transferência nesse leito.
              Se outro leito for registrado, a decisão aparece como divergente na tela de integração.</p>
          )}
        </div>
      )}
      <details className="small" style={{ marginTop: 10 }}>
        <summary>Regras de compatibilidade</summary>
        <ul>{rules.map((r) => <li key={r}>{r}</li>)}</ul>
      </details>
    </Card>
  );
}
