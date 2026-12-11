import { ExternalLink } from "lucide-react";
import { api } from "../lib/api";
import { useAsync } from "../lib/hooks";
import { Badge, Card, Page } from "../components/ui";

export default function Workflows() {
  const st = useAsync(() => api.get<{ online: boolean; url: string; tabs?: { id: string; label: string }[]; nodes?: number; error?: string }>("/workflows/nodered"), []);
  const schedules = useAsync(() => api.get<{ connector: string; name: string; schedule_hint: string }[]>("/workflows/schedules"), []);

  return (
    <Page
      title="Workflow Studio"
      subtitle="Automações visuais com Node-RED: agendamento de coletas, alertas e integrações via API do Mirante."
      actions={<a className="btn" href={st.data?.url ?? "http://localhost:1880"} target="_blank" rel="noreferrer"><ExternalLink size={15} /> Abrir Node-RED</a>}
    >
      <div className="grid g3">
        <Card title="Node-RED" extra={<Badge color={st.data?.online ? "#22c55e" : "#ef4444"}>{st.data?.online ? "online" : "offline"}</Badge>}>
          {st.data?.online ? (
            <div className="stack" style={{ gap: 6 }}>
              <span>{st.data.nodes} nós em {st.data.tabs?.length} fluxos:</span>
              {st.data.tabs?.map((t) => <span key={t.id} className="badge">{t.label}</span>)}
            </div>
          ) : (
            <span className="muted">Suba o serviço com <code>podman compose up -d nodered</code>. {st.data?.error}</span>
          )}
        </Card>
        <Card title="Como funciona" className="span2">
          <ul className="muted" style={{ margin: 0, paddingLeft: 18, lineHeight: 1.7 }}>
            <li>O fluxo <b>Coletas agendadas</b> chama <code>POST /api/connectors/&lt;conector&gt;/run</code> em intervalos.</li>
            <li>O fluxo <b>Alerta de queimadas</b> consulta <code>/api/risk/ranking</code> e dispara um aviso quando um ativo passa de “alto”.</li>
            <li>Com autenticação ligada, os fluxos usam o cabeçalho <code>X-Mirante-Token</code> (variável <code>MIRANTE_AUTOMATION_TOKEN</code>).</li>
            <li>Toda chamada fica registrada na trilha de auditoria (Governance).</li>
          </ul>
        </Card>
      </div>
      <Card title="Agendamentos sugeridos por fonte">
        <div className="grid g4">
          {schedules.data?.map((s) => (
            <div key={s.connector} className="list-item"><span>{s.name}</span><span className="muted small">{s.schedule_hint}</span></div>
          ))}
        </div>
      </Card>
      {st.data?.online && <iframe className="embed" src={st.data.url} title="Node-RED" />}
    </Page>
  );
}
