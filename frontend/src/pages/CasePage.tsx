import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ArrowLeft, BrainCircuit, Download, Network } from "lucide-react";
import { api } from "../lib/api";
import { statuses, type CaseDetail, type Evidence } from "../lib/cases";
import { fmt, fmtDateTime, RISK_COLORS } from "../lib/format";
import { useAsync } from "../lib/hooks";
import { Badge, Button, Card, ErrorBox, Loading, Page } from "../components/ui";
import { Source } from "../components/Origins";
import CaseMap from "../components/CaseMap";

const actions: Record<string, string> = {
  create: "Abertura", refresh: "Novas evidências", claim: "Caso assumido",
  comment: "Comentário", close: "Encerramento", dismiss: "Descarte",
};

function FireList({ evidence }: { evidence: Evidence }) {
  return (
    <div className="fire-list">
      {evidence.evidencias.focos.map((fire) => (
        <details key={fire.id}>
          <summary>{fmt(fire.dist_km)} km · {fire.title} · {fmtDateTime(fire.at)}</summary>
          <p className="small">{fire.id} · {fmt(fire.lat, 5)}, {fmt(fire.lon, 5)} · FRP {fmt(fire.frp)} MW</p>
          {fire.origin ? <Source origin={fire.origin} /> : <span className="muted small">Sem coleta vinculada.</span>}
        </details>
      ))}
    </div>
  );
}

function CaseView({ id }: { id: string }) {
  const path = `/cases/${id}`;
  const info = useAsync(() => api.get<CaseDetail>(path), [id]);
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();
  const item = info.data;

  if (info.error) return <Page title="Caso"><ErrorBox error={info.error} /></Page>;
  if (!item) return <Loading />;
  const { evidence } = item;
  const asset = encodeURIComponent(item.asset_id);
  const editable = item.can_edit && (item.status === "open" || item.status === "investigating");
  const act = async (action: string) => {
    setBusy(true);
    setError(undefined);
    try {
      info.setData(await api.post<CaseDetail>(path + "/actions", { action, note, version: item.version }));
      setNote("");
    } catch (err) {
      setError(String(err));
      await info.reload();
    } finally {
      setBusy(false);
    }
  };
  const download = async () => {
    try {
      const record = await api.get<CaseDetail>(path + "/export");
      const link = document.createElement("a");
      link.href = URL.createObjectURL(new Blob([JSON.stringify(record, null, 2)], { type: "application/json" }));
      link.download = `mirante-caso-${id}.json`;
      link.click();
      setTimeout(() => URL.revokeObjectURL(link.href), 1000);
    } catch (err) {
      setError(String(err));
    }
  };

  return (
    <Page title={`Caso #${id} · ${item.asset_name}`} subtitle={`${item.uf} · ${statuses[item.status]} · ${item.assignee ?? "Sem responsável"}`}
      actions={<>
        <Link className="btn" to={`/atlas?project=${item.project_id}`}><ArrowLeft size={15} /> Triagem</Link>
        <Button onClick={download}><Download size={15} /> Exportar JSON</Button>
      </>}>
      <ErrorBox error={error} />
      {evidence.reference_date && <div className="reference-note">
        {item.demo ? "Simulação com focos fictícios" : "Análise histórica com o cadastro atual de usinas"} ·
        janela encerrada em {evidence.reference_date.split("-").reverse().join("/")}
      </div>}
      <div className="case-grid">
        <div className="stack">
          <Card title="Exposição da usina" extra={<Badge color={RISK_COLORS[item.level]}>{fmt(item.score)} / 100 · {item.level}</Badge>}>
            <div className="stack">
              <div className="row wrap gap spread">
                <strong>{item.count} {item.count === 1 ? "foco" : "focos"} em até 50 km · 7 dias</strong>
                <span>Mais próximo a {fmt(item.distance)} km</span>
              </div>
              {evidence.as_of && <span className="small muted">Exposição calculada até {fmtDateTime(evidence.as_of)}</span>}
              <CaseMap evidence={evidence} />
              <div className="score-parts">
                {Object.entries(evidence.componentes).map(([key, value]) => (
                  <div key={key}><span className="muted small">{key.replace("_", " ")}</span><strong>{fmt(value)}</strong></div>
                ))}
              </div>
              <span className="muted small">A pontuação mede exposição. A proximidade de um foco, por si só, não confirma danos.</span>
              <div className="row wrap gap">
                <Link to={`/entity/${asset}`}>Ficha da usina</Link>
                <Link to={`/graph?focus=${asset}`} className="row gap-sm"><Network size={15} /> Grafo</Link>
                <span className="muted small">{evidence.source === "seed:mirante" ? "Cadastro inicial" : evidence.source}</span>
                {evidence.ceg && <span>CEG {evidence.ceg}</span>}
                {evidence.potencia_mw != null && <span>{fmt(evidence.potencia_mw)} MW</span>}
              </div>
              {evidence.origin && <Source origin={evidence.origin} />}
            </div>
          </Card>
          <Card title="Focos por distância" extra={<span className="muted small">FRP total · {fmt(evidence.evidencias.frp_total)} MW</span>}>
            <FireList evidence={evidence} />
          </Card>
        </div>
        <div className="stack">
          <Card title="Decisão" extra={<Link className="btn btn-sm" to={`/copilot?case=${id}`}><BrainCircuit size={14} /> Resumir no Assistente</Link>}>
            {editable ? (
              <div className="stack">
                {!item.assignee && <div><Button disabled={busy} variant="primary" onClick={() => act("claim")}>Assumir caso</Button></div>}
                <label>Comentário ou justificativa
                  <textarea rows={4} value={note} maxLength={2000} onChange={(e) => setNote(e.target.value)} placeholder="Registre a análise e o motivo da decisão." />
                </label>
                <div className="row wrap gap-sm">
                  {!item.can_finish && <span className="muted small">O responsável ou administrador pode finalizar o caso.</span>}
                  <Button disabled={busy || !note.trim()} onClick={() => act("comment")}>Comentar</Button>
                  <Button disabled={busy || !item.can_finish || !note.trim()} variant="danger" onClick={() => act("dismiss")}>Descartar</Button>
                  <Button disabled={busy || !item.can_finish || !note.trim()} variant="primary" onClick={() => act("close")}>Encerrar</Button>
                </div>
              </div>
            ) : <span>{item.can_edit ? statuses[item.status] : "Acesso de leitura"}</span>}
          </Card>
          <Card title="Histórico">
            <ol className="case-history">
              {[...item.history].reverse().map((entry) => (
                <li key={entry.id}>
                  <strong>{actions[entry.action]}</strong>
                  <div className="muted small">{entry.actor} · {fmtDateTime(entry.at)}</div>
                  {entry.note && <p>{entry.note}</p>}
                  {entry.previous_evidence && <details><summary>Evidências anteriores · {fmt(entry.previous_evidence.score)} pontos</summary>
                    <FireList evidence={entry.previous_evidence} /></details>}
                </li>
              ))}
            </ol>
          </Card>
        </div>
      </div>
    </Page>
  );
}

export default function CasePage() {
  const { id = "" } = useParams();
  return <CaseView key={id} id={id} />;
}
