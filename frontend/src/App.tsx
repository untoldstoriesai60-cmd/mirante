import { lazy, Suspense } from "react";
import { BrowserRouter, Route, Routes } from "react-router-dom";
import Layout from "./components/Layout";
import { Loading } from "./components/ui";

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

export default function App() {
  return (
    <BrowserRouter>
      <Suspense fallback={<Loading />}>
        <Routes>
          <Route element={<Layout />}>
            <Route index element={<CommandCenter />} />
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
            <Route path="*" element={<div className="page"><h1>Página não encontrada</h1></div>} />
          </Route>
        </Routes>
      </Suspense>
    </BrowserRouter>
  );
}
