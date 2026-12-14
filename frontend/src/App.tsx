import { lazy, Suspense } from "react";
import { BrowserRouter, Navigate, Route, Routes, useLocation } from "react-router-dom";
import Layout from "./components/Layout";
import { Loading } from "./components/ui";

const Continuity = lazy(() => import("./pages/Continuity"));
const Explorer = lazy(() => import("./pages/Explorer"));
const Processes = lazy(() => import("./pages/Processes"));
const Research = lazy(() => import("./pages/Research"));
const Situation = lazy(() => import("./pages/Situation"));
const Defense = lazy(() => import("./pages/Defense"));
const Municipal = lazy(() => import("./pages/Municipal"));
const Plans = lazy(() => import("./pages/Plans"));
const Center = lazy(() => import("./pages/Center"));
const Solutions = lazy(() => import("./pages/Solutions"));
const Studio = lazy(() => import("./pages/Studio"));
const Documents = lazy(() => import("./pages/Documents"));
const Portal = lazy(() => import("./pages/Portal"));
const Contracts = lazy(() => import("./pages/Contracts"));
const Timeline = lazy(() => import("./pages/Timeline"));
const Lineage = lazy(() => import("./pages/Lineage"));
const Evaluations = lazy(() => import("./pages/Evaluations"));
const Monitoring = lazy(() => import("./pages/Monitoring"));
const CasePage = lazy(() => import("./pages/CasePage"));
const CommandCenter = lazy(() => import("./pages/CommandCenter"));
const GeoIntel = lazy(() => import("./pages/GeoIntel"));
const Globe3D = lazy(() => import("./pages/Globe3D"));
const KnowledgeGraph = lazy(() => import("./pages/KnowledgeGraph"));
const SearchPage = lazy(() => import("./pages/SearchPage"));
const Copilot = lazy(() => import("./pages/Copilot"));
const AgentStudio = lazy(() => import("./pages/AgentStudio"));
const DataHub = lazy(() => import("./pages/DataHub"));
const Ontology = lazy(() => import("./pages/Ontology"));
const EntityPage = lazy(() => import("./pages/EntityPage"));
const Operations = lazy(() => import("./pages/Operations"));
const Analytics = lazy(() => import("./pages/Analytics"));
const ScenarioLab = lazy(() => import("./pages/ScenarioLab"));
const Governance = lazy(() => import("./pages/Governance"));
const Cop = lazy(() => import("./pages/Cop"));
const Investigation = lazy(() => import("./pages/Investigation"));
const Resolution = lazy(() => import("./pages/Resolution"));
const Lake = lazy(() => import("./pages/Lake"));
const Sources = lazy(() => import("./pages/Sources"));
const ActionTypes = lazy(() => import("./pages/ActionTypes"));
const Privacy = lazy(() => import("./pages/Privacy"));
const AIGovernance = lazy(() => import("./pages/AIGovernance"));
const EdgeSync = lazy(() => import("./pages/EdgeSync"));
const CommandPost = lazy(() => import("./pages/CommandPost"));
const HospitalCentral = lazy(() => import("./pages/saude/Central"));
const HospitalBeds = lazy(() => import("./pages/saude/Beds"));
const HospitalAllocation = lazy(() => import("./pages/saude/Allocation"));
const HospitalDischarges = lazy(() => import("./pages/saude/Discharges"));
const HospitalSurgery = lazy(() => import("./pages/saude/Surgery"));
const HospitalRoster = lazy(() => import("./pages/saude/Roster"));
const HospitalIntegration = lazy(() => import("./pages/saude/Integration"));
const HealthNetwork = lazy(() => import("./pages/saude/Network"));

function Start() {
  const { search, hash } = useLocation();
  if (new URLSearchParams(search).has("project")) return <Navigate to={"/atlas" + search + hash} replace />;
  return <Portal />;
}

export default function App() {
  return (
    <BrowserRouter>
      <Suspense fallback={<Loading />}>
        <Routes>
          <Route element={<Layout />}>
            <Route index element={<Start />} />
            <Route path="atlas/municipios" element={<Municipal />} />
            <Route path="atlas" element={<CommandCenter />} />
            <Route path="atlas/linha-do-tempo" element={<Timeline />} />
            <Route path="defesa/prontidao" element={<Continuity view="board" />} />
            <Route path="nucleo/continuidade" element={<Continuity view="graph" />} />
            <Route path="ia/relatorios" element={<Continuity view="report" />} />
            <Route path="defesa/sala" element={<Situation />} />
            <Route path="defesa/cop" element={<Cop />} />
            <Route path="atlas/investigacao" element={<Investigation />} />
            <Route path="nucleo/explorador" element={<Explorer />} />
            <Route path="nucleo/processos" element={<Processes />} />
            <Route path="nucleo/resolucao" element={<Resolution />} />
            <Route path="nucleo/lake" element={<Lake />} />
            <Route path="nucleo/fontes" element={<Sources />} />
            <Route path="nucleo/tipos-de-acao" element={<ActionTypes />} />
            <Route path="infra/privacidade" element={<Privacy />} />
            <Route path="infra/borda" element={<EdgeSync />} />
            <Route path="ia/governanca" element={<AIGovernance />} />
            <Route path="defesa/posto" element={<CommandPost />} />
            <Route path="defesa/turnos" element={<Situation history />} />
            <Route path="defesa" element={<Defense />} />
            <Route path="saude" element={<HospitalCentral />} />
            <Route path="saude/leitos" element={<HospitalBeds />} />
            <Route path="saude/alocacao" element={<HospitalAllocation />} />
            <Route path="saude/altas" element={<HospitalDischarges />} />
            <Route path="saude/cirurgias" element={<HospitalSurgery />} />
            <Route path="saude/escala" element={<HospitalRoster />} />
            <Route path="saude/integracao" element={<HospitalIntegration />} />
            <Route path="saude/rede" element={<HealthNetwork />} />
            <Route path="defesa/rodadas" element={<Defense history />} />
            <Route path="solucoes" element={<Solutions />} />
            <Route path="nucleo/precos" element={<Research />} />
            <Route path="ia/laboratorio" element={<Research lab />} />
            <Route path="nucleo/acoes" element={<Plans />} />
            <Route path="nucleo/operacoes" element={<Center />} />
            <Route path="nucleo" element={<DataHub />} />
            <Route path="nucleo/contratos" element={<Contracts />} />
            <Route path="nucleo/linhagem" element={<Lineage />} />
            <Route path="atlas/cadastros" element={<Studio mode="facilities" />} />
            <Route path="nucleo/monitores" element={<Studio mode="watches" />} />
            <Route path="nucleo/aplicativos" element={<Studio mode="apps" />} />
            <Route path="ia/documentos" element={<Documents />} />
            <Route path="ia" element={<Copilot />} />
            <Route path="ia/avaliacoes" element={<Evaluations />} />
            <Route path="infra" element={<Monitoring />} />
            <Route path="cases/:id" element={<CasePage />} />
            <Route path="geo" element={<GeoIntel />} />
            <Route path="geo/3d" element={<Globe3D />} />
            <Route path="graph" element={<KnowledgeGraph />} />
            <Route path="search" element={<SearchPage />} />
            <Route path="copilot" element={<Copilot />} />
            <Route path="agents" element={<AgentStudio />} />
            <Route path="data" element={<DataHub />} />
            <Route path="ontology" element={<Ontology />} />
            <Route path="entity/:id" element={<EntityPage />} />
            <Route path="workflows" element={<Operations />} />
            <Route path="dashboards" element={<Operations dashboards />} />
            <Route path="analytics" element={<Analytics />} />
            <Route path="scenarios" element={<ScenarioLab />} />
            <Route path="governance" element={<Governance />} />
            <Route path="*" element={<div className="page"><h1>Página não encontrada</h1><a href="/">Voltar aos produtos</a></div>} />
          </Route>
        </Routes>
      </Suspense>
    </BrowserRouter>
  );
}
