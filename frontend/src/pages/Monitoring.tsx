import { Link } from "react-router-dom";
import { RefreshCw } from "lucide-react";
import { api } from "../lib/api";
import { fmtDateTime, fmtInt } from "../lib/format";
import { useAsync } from "../lib/hooks";
import type { Connector, Status } from "../lib/types";
import { products, type Overview } from "../lib/products";
import { useInstallation } from "../lib/installation";
import { Badge, Button, Card, Empty, ErrorBox, Loading, Page, Stat } from "../components/ui";

function Service({ name, label, ok }: { name: string; label: string; ok?: boolean }) {
  return <div className="list-item wrap">
    <span>{name}</span><Badge color={ok == null ? "#aaa" : ok ? "#4ade80" : "#fbbf24"}>{label}</Badge>
  </div>;
}

function InstallationCard() {
  const { data: inst } = useInstallation();
  if (!inst) return null;
  const names = Object.fromEntries(products.map((p) => [p.id, p.name]));
  return <Card title="Instalação" extra={<Badge>{inst.segmento_nome}</Badge>}>
    <Service name="Edição" label={inst.edicao_nome} />
    {inst.cliente && <Service name="Cliente" label={inst.cliente} />}
    <Service name="Produtos" label={inst.produtos.map((p) => names[p] ?? p).join(", ")} />
    {inst.modulos.map((m) => <Service key={m.chave} name={`${names[m.produto] ?? m.produto} · ${m.nome}`}
      label={m.ligado ? "Ligado" : m.segmentos.includes(inst.segmento) ? "Desligado" : "Só para governo"} ok={m.ligado || undefined} />)}
    <p className="small muted">{inst.edicao_descricao} A edição é definida na configuração do servidor
      (MIRANTE_EDICAO, MIRANTE_PRODUTOS e MIRANTE_MODULOS_DESLIGADOS). Rotas de módulos desligados respondem 403.</p>
  </Card>;
}

export default function Monitoring() {
  const overview = useAsync(() => api.get<Overview>("/platform/overview"), [], 30000);
  const services = useAsync(() => api.get<Status>("/status"), [], 30000);
  const node = useAsync(() => api.get<{ online: boolean }>("/workflows/nodered"), [], 30000);
  const feeds = useAsync(() => api.get<Connector[]>("/connectors"), [], 30000);
  const requests = [overview, services, node, feeds];
  const stats = overview.data;
  const status = services.data;
  const available = feeds.data?.filter((c) => c.status === "ready");
  const issues = available?.filter((c) => c.last_run?.status === "error" || (c.last_success && c.stale));
  const inactive = available?.filter((c) => !c.last_run);
  const worker = { online: "Ativo", disabled: "Desativado", stopped: "Interrompido" };
  return <Page title="Monitoramento" subtitle="Estado desta instância e das coletas. Atualização a cada 30 segundos."
    actions={<Button disabled={requests.some((r) => r.loading)} onClick={() => requests.forEach((r) => r.reload())}><RefreshCw size={15} /> Atualizar</Button>}>
    <ErrorBox error={requests.find((r) => r.error)?.error} />
    {!stats && overview.loading && <Loading />}
    {stats && <>
      <div className="grid g4">
        <Stat label="Na fila" value={fmtInt(stats.queued)} hint={<Link to="/data?view=runs&status=queued">Ver fila</Link>} />
        <Stat label="Em execução" value={fmtInt(stats.running)} accent="#000000" hint={<Link to="/data?view=runs&status=running">Acompanhar</Link>} />
        <Stat label="Concluídas em 24 h" value={fmtInt(stats.success_24h)} accent="#55dcb8" hint="Coletas e importações" />
        <Stat label="Falhas em 24 h" value={fmtInt(stats.errors_24h)} accent={stats.errors_24h ? "#f87171" : undefined}
          hint={<Link to="/data?view=runs&status=error">Histórico de falhas</Link>} />
      </div>
      {stats.worker !== "online" && stats.queued > 0 &&
        <div className="reference-note">Há coletas aguardando. Confira se o serviço responsável pela fila está ativo em alguma instância da API.</div>}
    </>}
    <div className="grid g2">
      <Card title="Serviços" extra={stats && <span className="muted small">{fmtDateTime(stats.checked_at)}</span>}>
        {stats && <>
          <Service name={`API · v${stats.version}`} label={overview.error ? "Sem resposta" : "Online"} ok={!overview.error} />
          <Service name="Processador da fila local" label={worker[stats.worker]} ok={stats.worker === "online"} />
        </>}
        {status && <>
          <Service name="Banco de dados" label={status.database.dialect === "postgresql" ? "PostgreSQL" : "SQLite"} ok={!services.error} />
          <Service name="pgvector" label={status.database.pgvector ? "Ativo" : "Opcional"} ok={status.database.pgvector || undefined} />
          <Service name="Apache AGE" label={status.database.age ? "Ativo" : "Opcional"} ok={status.database.age || undefined} />
          <Service name="Autenticação" label={status.auth_enabled ? "Keycloak configurado" : "Modo individual"} />
          <Service name="Ollama" label={!status.llm.online ? "Offline" : status.llm.chat_model_ready ? status.llm.chat_model : "Modelo ausente"}
            ok={!!status.llm.chat_model_ready} />
        </>}
        {node.data && <Service name="Node-RED" label={node.data.online ? "Online" : "Offline"} ok={node.data.online} />}
        <div className="row gap wrap service-links">
          <Link to="/governance">Permissões e auditoria</Link><Link to="/workflows?tab=nodered">Node-RED</Link>
        </div>
      </Card>
      <Card title="Fontes que exigem atenção" extra={issues && <Badge>{issues.length} de {available?.length}</Badge>}>
        {!available && feeds.loading && <Loading />}
        {issues?.length === 0 && <Empty>Sem falhas recentes ou alertas de atualização.</Empty>}
        {issues?.map((c) => <div key={c.key} className="list-item wrap">
          <div className="stack">
            <strong>{c.name}</strong>
            <span className="muted small">{c.last_success ? "Último sucesso · " + fmtDateTime(c.last_success) : "Sem coleta válida"}</span>
            <Link to={`/data?view=runs&connector=${c.key}`}>Conferir histórico</Link>
          </div>
          <Badge color="#fbbf24">{c.last_run?.status === "error" ? "Última coleta falhou" : "Desatualizada"}</Badge>
        </div>)}
        <p className="small muted">Os alertas consideram falhas na última execução e os prazos de atualização do INPE e da ANEEL. Ollama e Node-RED são opcionais.</p>
        {!!inactive?.length && <details className="inactive-feeds">
          <summary>Fontes ainda não utilizadas · {inactive.length}</summary>
          {inactive.map((c) => <div className="list-item wrap" key={c.key}>{c.name}</div>)}
        </details>}
        <Link to="/data">Ver todas as fontes</Link>
      </Card>
      <InstallationCard />
    </div>
  </Page>;
}
