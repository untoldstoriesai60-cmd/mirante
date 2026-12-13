import { useState } from "react";
import { Send } from "lucide-react";
import { Badge, Button, Card, ErrorBox, Loading, Page, Stat } from "../../components/ui";
import { fmtDateTime } from "../../lib/format";
import { useAsync, useCanAnalyze } from "../../lib/hooks";
import { type NetworkRow, errorMessage, hospitalApi, pct, useHospital } from "../../lib/hospital";
import "./saude.css";

const KINDS: [string, string][] = [["enfermaria", "Enfermaria"], ["pediatria", "Pediatria"], ["semi", "Semi"], ["uti", "UTI"], ["ps", "PS"]];

const occ = (c?: { operational?: number; total?: number; occupied?: number; reserved?: number }) => {
  if (!c) return null;
  const base = c.operational ?? c.total ?? 0;
  return base ? ((c.occupied ?? 0) + (c.reserved ?? 0)) / base : null;
};

/** Visão da secretaria ou da central: só números agregados de cada hospital, sem dados de pacientes. */
export default function NetworkPage() {
  const { data, error, reload } = useAsync(() => hospitalApi.network(), [], 60000);
  const { code, hospital } = useHospital();
  const canAct = useCanAnalyze();
  const [fail, setFail] = useState<string>();
  const publish = async () => {
    setFail(undefined);
    try {
      await hospitalApi.publish(code);
      reload();
    } catch (e) {
      setFail(errorMessage(e));
    }
  };
  return (
    <Page title="Rede de saúde"
      subtitle="Leitos e superlotação de cada hospital da rede, a partir dos boletins agregados que cada um publica. Nenhum dado de paciente sai do hospital."
      actions={hospital && canAct ? <Button onClick={publish}><Send size={14} /> Publicar boletim de {hospital.name}</Button> : undefined}>
      <ErrorBox error={error ?? fail} />
      {!data ? <Loading /> : (
        <>
          <div className="kpi-row">
            {KINDS.filter(([k]) => data.totals[k]).map(([k, label]) => {
              const t = data.totals[k];
              return <Stat key={k} label={`${label}: ocupação da rede`} value={pct(occ(t))} hint={`${freeText(t.free ?? 0)} de ${t.total ?? 0}`} />;
            })}
          </div>
          <Card title={`Hospitais (${data.hospitals.length})`} extra={<span className="muted small">{data.rule}</span>}>
            <div className="table-wrap">
              <table className="hosp-net">
                <thead>
                  <tr><th>Hospital</th>{KINDS.map(([k, l]) => <th key={k}>{l}</th>)}<th>Aguardando leito</th><th>NEDOCS</th><th>Boletim</th></tr>
                </thead>
                <tbody>
                  {data.hospitals.map((h) => <Row key={h.hospital} h={h} />)}
                </tbody>
              </table>
            </div>
          </Card>
          <Card title="Como funciona">
            <ul className="small">
              <li>Cada hospital gera o boletim no próprio Mirante (botão acima ou <code>GET /api/saude-rede/boletim</code>) e envia para a instalação da secretaria ou da central (<code>POST /api/saude-rede/boletins</code>).</li>
              <li>O boletim só tem contagens por tipo de leito, pacientes aguardando por tipo e o escore NEDOCS. Campos com dados de pacientes são recusados.</li>
              <li>Contagens pequenas de pacientes aguardando aparecem como "&lt;5", para não permitir identificar alguém.</li>
            </ul>
          </Card>
        </>
      )}
    </Page>
  );
}

function Row({ h }: { h: NetworkRow }) {
  return (
    <tr>
      <td><strong>{h.name}</strong>{h.simulated && <> <Badge>sintético</Badge></>}</td>
      {KINDS.map(([k]) => {
        const c = h.kinds[k];
        const o = occ(c);
        return (
          <td key={k}>{c ? (
            <>
              <span className={o != null && o >= 0.95 ? "warn" : ""}>{pct(o)}</span>
              <div className="muted small">{freeText(c.free ?? 0)} / {c.total ?? 0}</div>
            </>) : "—"}</td>
        );
      })}
      <td className="small">{Object.entries(h.waiting).map(([k, v]) => `${k}: ${v}`).join(" · ") || "—"}</td>
      <td>{h.nedocs != null ? <Badge color={h.nedocs > 140 ? "#aa342b" : h.nedocs > 100 ? "#bd6800" : undefined}>{Math.round(h.nedocs)}</Badge> : "—"}</td>
      <td className="small">{fmtDateTime(h.at)}<div className={h.age_hours > 2 ? "warn" : "muted"}>{h.age_hours > 2 ? `atrasado ${Math.round(h.age_hours)} h` : "atual"}</div></td>
    </tr>
  );
}

function freeText(n: number) {
  return `${n} ${n === 1 ? "livre" : "livres"}`;
}
