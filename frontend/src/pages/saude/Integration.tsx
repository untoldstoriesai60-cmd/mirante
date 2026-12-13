import { useState } from "react";
import { Check, Send, X } from "lucide-react";
import { Badge, Button, Card, ErrorBox, Loading, Stat } from "../../components/ui";
import { postText } from "../../lib/api";
import { fmtDateTime } from "../../lib/format";
import { useAsync } from "../../lib/hooks";
import { ACTION_COLORS, ACTION_LABELS, type Action, errorMessage, hospitalApi } from "../../lib/hospital";
import HospitalFrame, { useHosp } from "./Frame";

export default function IntegrationPage() {
  return (
    <HospitalFrame title="Integração e conciliação"
      subtitle="Mensagens recebidas do prontuário (HL7 v2 ADT ou FHIR R4) e decisões do Mirante que ainda precisam aparecer no sistema de origem.">
      <IntegrationBody />
    </HospitalFrame>
  );
}

const EVENT_COLORS = { aplicado: "#239260", ignorado: "#8a8a8a", erro: "#aa342b" } as const;
const EVENT_LABELS: Record<string, string> = {
  A01: "internação", A02: "transferência", A03: "alta", A04: "atendimento no PS", A05: "pré-internação", A08: "atualização",
  A11: "internação cancelada", A12: "transferência cancelada", A13: "alta cancelada", A14: "aguarda internação",
  A20: "situação do leito", A27: "pedido de leito cancelado",
};

function IntegrationBody() {
  const { code, tick, canAct } = useHosp();
  const [only, setOnly] = useState("");
  const events = useAsync(() => hospitalApi.events(code, only || undefined), [code, tick, only], 30000);
  const actions = useAsync(() => hospitalApi.actions(code, "pendente,divergente"), [code, tick], 30000);
  const [fail, setFail] = useState<string>();
  const check = async (a: Action, situacao: "confirmado" | "dispensado") => {
    setFail(undefined);
    let nota = "";
    if (situacao === "dispensado") {
      nota = window.prompt("Por que esta decisão foi dispensada?") ?? "";
      if (!nota) return;
    }
    try {
      await hospitalApi.checkAction(code, a.id, situacao, nota);
      actions.reload();
    } catch (e) {
      setFail(errorMessage(e));
    }
  };
  const stats = events.data?.last_24h;
  return (
    <div className="stack">
      {stats && (
        <div className="kpi-row">
          <Stat label="Mensagens em 24 h" value={stats.total} />
          <Stat label="Com erro" value={stats.errors} accent={stats.errors ? "#aa342b" : undefined} />
          <Stat label="Ignoradas" value={stats.ignored} hint="atendimento desconhecido" />
          <Stat label="Última mensagem" value={stats.minutes_since_last == null ? "—" : `${Math.round(stats.minutes_since_last)} min`}
            hint={stats.last_received ? fmtDateTime(stats.last_received) : "nada recebido"} accent={(stats.minutes_since_last ?? 999) > 30 ? "#bd6800" : undefined} />
          <Stat label="Decisões pendentes" value={actions.data?.counts.pendente ?? 0} />
          <Stat label="Divergentes" value={actions.data?.counts.divergente ?? 0} accent={actions.data?.counts.divergente ? "#aa342b" : undefined} />
        </div>
      )}
      <ErrorBox error={fail} />
      <Card title="Decisões a conferir" extra={<span className="muted small">confirmadas automaticamente quando o prontuário registra o mesmo leito</span>}>
        {!actions.data ? <Loading /> : actions.data.actions.length === 0 ? <p className="muted">Nada pendente.</p> : (
          <div className="table-wrap" style={{ maxHeight: 380 }}>
            <table>
              <thead><tr><th>Quando</th><th>Decisão</th><th>Onde lançar</th><th>Situação</th><th>Detalhe</th>{canAct && <th />}</tr></thead>
              <tbody>
                {actions.data.actions.map((a) => (
                  <tr key={a.id}>
                    <td className="small">{fmtDateTime(a.at)}<div className="muted">{a.username}</div></td>
                    <td>{ACTION_LABELS[a.kind] ?? a.kind}{a.bed ? ` · ${a.bed}` : ""}</td>
                    <td>{a.target_label}</td>
                    <td><Badge color={ACTION_COLORS[a.status]}>{a.status}</Badge></td>
                    <td className="small">{String(a.detail.instrucao ?? a.detail.motivo ?? "")}{a.note ? <div className="warn">{a.note}</div> : null}</td>
                    {canAct && (
                      <td className="row gap-sm">
                        <Button small onClick={() => check(a, "confirmado")} title="Já lançado no sistema de origem"><Check size={12} /></Button>
                        <Button small variant="ghost" onClick={() => check(a, "dispensado")} title="Dispensar, com justificativa"><X size={12} /></Button>
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
      <Card title="Mensagens recebidas" extra={
        <select value={only} onChange={(e) => setOnly(e.target.value)} aria-label="Situação">
          <option value="">Todas</option><option value="aplicado">Aplicadas</option><option value="erro">Com erro</option><option value="ignorado">Ignoradas</option>
        </select>}>
        {!events.data ? <Loading /> : (
          <div className="table-wrap" style={{ maxHeight: 420 }}>
            <table>
              <thead><tr><th>Recebida</th><th>Evento</th><th>Origem</th><th>Local</th><th>Situação</th><th>Detalhe</th></tr></thead>
              <tbody>
                {events.data.events.map((e) => (
                  <tr key={e.id}>
                    <td className="small">{fmtDateTime(e.received_at)}</td>
                    <td><code>{e.kind}</code> {EVENT_LABELS[e.kind] ?? ""}</td>
                    <td className="small">{e.source.toUpperCase()}{e.message_id ? ` · ${e.message_id}` : ""}</td>
                    <td>{e.unit ?? "—"}{e.bed ? ` · ${e.bed}` : ""}</td>
                    <td><Badge color={EVENT_COLORS[e.status]}>{e.status}</Badge></td>
                    <td className="small">{e.detail}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
      {canAct && <Tester />}
    </div>
  );
}

const SAMPLE = (code: string) => [
  `MSH|^~\\&|PRONTUARIO|${code}|MIRANTE|MIRANTE|${new Date().toISOString().replace(/\D/g, "").slice(0, 14)}||ADT^A04^ADT_A01|TESTE1|P|2.5`,
  "EVN|A04",
  `PID|1||TESTE-1^^^${code}^MR||Teste^Paciente||19800101|F`,
  `PV1|1|E|PS-ADULTO^^^${code}||||||||||||||||TESTE-ATD-1`,
].join("\r");

function Tester() {
  const { code } = useHosp();
  const [text, setText] = useState(() => SAMPLE(code));
  const [reply, setReply] = useState<string>();
  const [fail, setFail] = useState<string>();
  const send = async () => {
    setFail(undefined);
    setReply(undefined);
    try {
      setReply(await postText(`/hospital/hl7?hospital=${encodeURIComponent(code)}`, text.replace(/\n/g, "\r")));
    } catch (e) {
      setFail(errorMessage(e));
    }
  };
  return (
    <Card title="Testar a integração HL7">
      <p className="muted small">Envie uma mensagem ADT como o prontuário enviaria. Em produção, a interface do prontuário (ou o motor de integração do hospital)
        chama <code>POST /api/hospital/hl7</code> com o token de automação e recebe um ACK por mensagem. Bundles FHIR R4 vão para <code>POST /api/hospital/fhir</code>.</p>
      <textarea className="mono" rows={6} value={text.replace(/\r/g, "\n")} onChange={(e) => setText(e.target.value)} aria-label="Mensagem HL7" />
      <div className="row gap-sm" style={{ marginTop: 8 }}>
        <Button onClick={send}><Send size={14} /> Enviar</Button>
        <ErrorBox error={fail} />
      </div>
      {reply && <pre className="small hl7-reply">{reply.replace(/\r/g, "\n")}</pre>}
    </Card>
  );
}
