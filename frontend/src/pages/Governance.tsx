import ProjectSettings from "../components/ProjectSettings";
import { RefreshCw } from "lucide-react";
import { useState } from "react";
import { api } from "../lib/api";
import { useAsync } from "../lib/hooks";
import { fmtDateTime } from "../lib/format";
import type { Status } from "../lib/types";
import { Badge, Button, Card, ErrorBox, Page } from "../components/ui";

interface Audit { id: number; at: string; username: string; roles: string[]; method: string; path: string; status_code: number; duration_ms: number; client: string }

export default function Governance() {
  const me = useAsync(() => api.get<{ username: string; roles: string[]; auth_enabled: boolean; email?: string }>("/governance/me"), []);
  const pol = useAsync(() => api.get<{ roles: string[]; policies: Record<string, string[]> }>("/governance/policies"), []);
  const admin = me.data?.roles.includes("admin");
  const audit = useAsync(() => admin ? api.get<Audit[]>("/governance/audit", { limit: 300 }) : Promise.resolve([]),
    [admin], admin ? 15_000 : undefined);
  const status = useAsync(() => api.get<Status>("/status"), []);
  const [syncMsg, setSyncMsg] = useState<string>();

  const syncAge = async () => {
    setSyncMsg("Sincronizando…");
    try {
      const r = await api.post<{ nodes: number; edges: number }>("/graph/age/sync");
      setSyncMsg(`Grafo AGE recriado: ${r.nodes} nós, ${r.edges} arestas.`);
    } catch (e) {
      setSyncMsg(e instanceof Error ? e.message : String(e));
    }
  };

  return (
    <Page title="Governança" subtitle="Identidade (Keycloak), papéis e permissões, e trilha de auditoria de toda operação que altera dados.">
      <ErrorBox error={me.error ?? pol.error} />
      {admin && <ProjectSettings />}
      <div className="grid g3">
        <Card title="Sessão atual">
          {me.data && (
            <dl className="kv">
              <dt>usuário</dt><dd>{me.data.username}</dd>
              <dt>papéis</dt><dd>{me.data.roles.map((r) => <Badge key={r}>{r}</Badge>)}</dd>
              <dt>autenticação</dt><dd>{me.data.auth_enabled ? <Badge color="#22c55e">Keycloak (OIDC)</Badge> : <Badge color="#eab308">modo local (sem login)</Badge>}</dd>
            </dl>
          )}
          {!me.data?.auth_enabled && <p className="muted small">Para uso em equipe, suba o Keycloak e defina <code>MIRANTE_AUTH_ENABLED=true</code>.</p>}
        </Card>
        <Card title="Papéis e permissões" className="span2">
          <div className="grid g3">
            {pol.data && pol.data.roles.map((r) => (
              <div key={r}>
                <Badge color={r === "admin" ? "#ef4444" : r === "analyst" ? "#f5a524" : "#a3a3a3"}>{r}</Badge>
                <ul className="muted small" style={{ paddingLeft: 18 }}>{pol.data!.policies[r].map((p) => <li key={p}>{p}</li>)}</ul>
              </div>
            ))}
          </div>
        </Card>
      </div>
      <Card title="Grafo Apache AGE" extra={<Badge color={status.data?.database.age ? "#22c55e" : "#737373"}>{status.data?.database.age ? "disponível" : "indisponível"}</Badge>}>
        <div className="row wrap gap">
          <Button onClick={syncAge} title="Apenas administradores" disabled={!admin || !status.data?.database.age}><RefreshCw size={14} /> Sincronizar ontologia → AGE</Button>
          <span className="muted">{syncMsg ?? "Espelha entidades e relações no grafo 'mirante' para consultas Cypher."}</span>
        </div>
      </Card>
      {admin && <Card title="Trilha de auditoria">
        <ErrorBox error={audit.error} />
        <div className="table-wrap" style={{ maxHeight: 480 }}>
          <table>
            <thead><tr><th>Quando</th><th>Usuário</th><th>Método</th><th>Rota</th><th>Status</th><th>Duração</th><th>Origem</th></tr></thead>
            <tbody>
              {audit.data?.map((a) => (
                <tr key={a.id}>
                  <td>{fmtDateTime(a.at)}</td>
                  <td>{a.username}</td>
                  <td><Badge>{a.method}</Badge></td>
                  <td title={a.path}>{a.path}</td>
                  <td><Badge color={a.status_code < 300 ? "#22c55e" : a.status_code < 500 ? "#eab308" : "#ef4444"}>{a.status_code}</Badge></td>
                  <td>{a.duration_ms} ms</td>
                  <td>{a.client}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>}
    </Page>
  );
}
