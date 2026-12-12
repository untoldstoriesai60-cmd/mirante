import { Link, useSearchParams } from "react-router-dom";
import { api } from "../lib/api";
import { useAsync } from "../lib/hooks";
import type { Projects } from "../lib/cases";
import type { Step, Widget } from "../lib/operations";
import { Badge, Empty, ErrorBox, Loading, Page } from "../components/ui";
import Dashboard from "../components/Dashboard";
import PipelineBuilder from "../components/PipelineBuilder";
import PipelineHistory from "../components/PipelineHistory";
import ViewEditor from "../components/ViewEditor";
import Workflows from "./Workflows";

const tabs = { editor: "Pipelines", pending: "Aprovações", history: "Histórico", nodered: "Node-RED" };
const baseWidgets: Widget[] = [{ type: "summary", wide: true }, { type: "cases" }, { type: "decisions" }];

export default function Operations({ dashboards = false }: { dashboards?: boolean }) {
  const [params, setParams] = useSearchParams();
  const projects = useAsync(() => api.get<Projects>("/projects"), [], 30000);
  const project = projects.data?.projects.find((p) => p.id === Number(params.get("project"))) ?? projects.data?.projects[0];
  const tab = params.get("tab") ?? "editor";
  const builder = project && <ViewEditor<Step> kind="pipeline" project={project} key={project.id}
    initial={project.demo ? [{ type: "claim", minimum: 0 }] : [
      { type: "collect", connector: "inpe_queimadas", params: { dias: "7", ...(project.reference_date ? { data_fim: project.reference_date } : {}) } },
      { type: "quality", minimum: 1 }, { type: "claim", minimum: 0 },
    ]} onRun={() => setParams({ project: String(project.id), tab: "history" })}>
    {(editor) => <PipelineBuilder editor={editor} />}
  </ViewEditor>;

  return <Page title={dashboards ? "Painéis" : "Fluxos de trabalho"}
    subtitle={dashboards ? "Organize indicadores, casos e decisões em painéis pessoais ou da equipe." :
      "Conecte coletas e condições. Revise as decisões antes de aplicar uma ação."}
    actions={project && <>
      {project.demo && <Badge color="#fbbf24">Simulação</Badge>}
      <select aria-label="Projeto" value={project.id} onChange={(e) => setParams({ project: e.target.value, tab })}>
        {projects.data?.projects.map((p) => <option value={p.id} key={p.id}>{p.name}</option>)}
      </select>
    </>}>
    {!dashboards && <div className="tabs">{Object.entries(tabs).map(([key, label]) =>
      <Link key={key} to={`/workflows?project=${project?.id ?? ""}&tab=${key}`} className={tab === key ? "tab active" : "tab"}>{label}</Link>
    )}</div>}
    <ErrorBox error={projects.error} />
    {!dashboards && tab === "nodered" ? <Workflows /> : !project ? projects.loading ? <Loading /> : <Empty>Sem projetos disponíveis.</Empty> :
      dashboards ? <ViewEditor<Widget> kind="dashboard" key={project.id} project={project} initial={baseWidgets}>
        {(editor) => <Dashboard project={project.id} editor={editor} />}
      </ViewEditor> :
      tab === "pending" || tab === "history" ?
        <PipelineHistory key={`${project.id}-${tab}`} project={project.id} pending={tab === "pending"} /> : builder}
  </Page>;
}
