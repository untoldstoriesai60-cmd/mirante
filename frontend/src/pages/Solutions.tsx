import { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import {
  Activity,
  ArrowUpRight,
  Boxes,
  Building2,
  Factory,
  HeartPulse,
  Landmark,
  Leaf,
  Ship,
  Wheat,
  Zap,
} from "lucide-react";
import { api } from "../lib/api";
import { useAsync } from "../lib/hooks";
import type { Projects, Project } from "../lib/cases";
import { root } from "../lib/studio";
import { commands, download, url, type Package, type Solution } from "../lib/solutions";
import { Badge, Button, Empty, ErrorBox, Loading, Page } from "../components/ui";
import SectorData from "../components/SectorData";
import TwinPanel from "../components/TwinPanel";
import "./studio.css";
import "../components/twins.css";

const icons = {
  saude: HeartPulse,
  agro: Wheat,
  ambiental: Leaf,
  governo: Landmark,
  logistica: Ship,
  industria: Factory,
  energia: Zap,
  none: Building2,
};
const hues = {
  saude: "#56ddc5",
  agro: "#d9b66e",
  ambiental: "#98cf7b",
  governo: "#7cb8ff",
  logistica: "#87d3f6",
  industria: "#b4a3e6",
  energia: "#f3ac53",
  none: "#ddd",
};

function Importer({ project, refresh }: { project: Project; refresh: () => void }) {
  const [text, setText] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [preview, setPreview] = useState<Solution>();
  async function inspect() {
    setError("");
    setPreview(undefined);
    setBusy(true);
    try {
      const body = JSON.parse(text);
      setPreview(await api.post<Solution>(root(project.id) + "/solutions/validate", body));
    } catch (e) {
      setError(e instanceof SyntaxError ? "Formato JSON inválido." : String(e));
    } finally {
      setBusy(false);
    }
  }
  async function install() {
    setBusy(true);
    setError("");
    try {
      await api.post(root(project.id) + "/solutions", preview);
      setPreview(undefined);
      setText("");
      refresh();
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <details className="twin-note">
      <summary>Importar extensão do projeto</summary>
      <div className="stack studio-form">
        <p className="small muted">
          Exporte uma solução, altere a chave e personalize o JSON. O arquivo só define blocos e ações
          permitidos. Revise textos e instruções antes de compartilhar com o projeto.
        </p>
        <input
          aria-label="Arquivo da extensão"
          type="file"
          accept=".json"
          disabled={busy}
          onChange={async (e) => {
            const f = e.target.files?.[0];
            if (!f) return;
            setPreview(undefined);
            setError("");
            setText("");
            e.target.value = "";
            if (f.size > 64000) return setError("O arquivo excede 64 KB.");
            setBusy(true);
            try {
              setText(await f.text());
            } catch {
              setError("Falha na leitura do arquivo.");
            } finally {
              setBusy(false);
            }
          }}
        />
        <textarea
          className="mono"
          rows={7}
          value={text}
          disabled={busy}
          maxLength={64000}
          aria-label="Manifesto JSON"
          onChange={(e) => {
            setText(e.target.value);
            setPreview(undefined);
          }}
        />
        <ErrorBox error={error} />
        {preview && (
          <div className="stack small">
            <b>
              {preview.name} · {preview.key} · {preview.unit}
            </b>
            {preview.guide}
            {preview.exercise && (
              <b>
                Exercício fictício · {preview.exercise.capacity} {preview.unit} de capacidade e{" "}
                {preview.exercise.demand} de demanda inicial. A instalação não cria unidades.
              </b>
            )}
            <span>
              {preview.items.length} blocos adicionais · {preview.actions.map((a) => commands[a]).join(" · ")}
            </span>
          </div>
        )}
        <div>
          <Button variant="primary" disabled={busy || !text.trim()} onClick={preview ? install : inspect}>
            {preview ? "Instalar no projeto" : "Validar extensão"}
          </Button>
        </div>
      </div>
    </details>
  );
}

function Library({ list, project, reload }: { list: Package[]; project: Project; reload: () => void }) {
  return (
    <div className="stack">
      <div className="row spread wrap gap">
        <h2>Biblioteca aberta</h2>
        <div className="row wrap gap">
          <a
            href="https://github.com/untoldstoriesai60-cmd/mirante/tree/main/biblioteca"
            target="_blank"
            rel="noreferrer"
          >
            Modelos no GitHub ↗
          </a>
          <a
            href="https://github.com/untoldstoriesai60-cmd/mirante/tree/main/sdk/python"
            target="_blank"
            rel="noreferrer"
          >
            SDK para Python ↗
          </a>
        </div>
      </div>
      {project.can_edit && <Importer project={project} refresh={reload} />}
      <div className="sector-list">
        {list.map(({ manifest: m, owner }) => {
          const Icon = icons[m.source];
          return (
            <article
              key={m.key}
              className="sector-card"
              style={{ "--sector": hues[m.source] } as React.CSSProperties}
            >
              <Link to={url(project.id, m.key)}>
                <div className="row spread">
                  <Icon size={28} strokeWidth={1.5} />
                  <ArrowUpRight size={18} />
                </div>
                <div className="row wrap gap">
                  <h2>{m.name}</h2>
                  {owner && <Badge>{owner}</Badge>}
                </div>
                <p>{m.description}</p>
              </Link>
              <div className="row spread wrap gap">
                <span className="small muted">
                  {m.object} · {m.unit}
                </span>
                <Button
                  small
                  title={"Exportar " + m.name}
                  onClick={() => download(m.key + ".json", JSON.stringify(m, null, 2))}
                >
                  Exportar JSON
                </Button>
              </div>
            </article>
          );
        })}
      </div>
    </div>
  );
}

function Sector({ project, m }: { project: Project; m: Solution }) {
  const [params] = useSearchParams();
  const nav = useNavigate();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const units = m.source === "none" || params.has("twin") || params.get("aba") === "unidades";
  const Icon = icons[m.source];
  async function create() {
    setBusy(true);
    setError("");
    try {
      const v = await api.post<{ id: number }>(root(project.id) + "/solutions/" + m.key + "/app");
      nav("/nucleo/aplicativos?project=" + project.id + "&view=" + v.id);
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="stack">
      <div className="row spread wrap gap">
        <div className="tabs">
          {m.source !== "none" && (
            <Link className={"tab" + (!units ? " active" : "")} to={url(project.id, m.key)}>
              <Icon size={15} /> Visão setorial
            </Link>
          )}
          <Link className={"tab" + (units ? " active" : "")} to={url(project.id, m.key) + "&aba=unidades"}>
            <Activity size={15} /> Gêmeos e cenários
          </Link>
        </div>
        {project.can_edit && (
          <Button disabled={busy} onClick={create}>
            <Boxes size={15} />
            Criar aplicativo pessoal
          </Button>
        )}
      </div>
      <ErrorBox error={error} />
      {units ? <TwinPanel project={project} m={m} /> : <SectorData project={project} m={m} />}
    </div>
  );
}

export default function Solutions() {
  const [params, setParams] = useSearchParams();
  const projects = useAsync(() => api.get<Projects>("/projects"));
  const list = projects.data?.projects || [];
  const project = params.has("project") ? list.find((p) => p.id === Number(params.get("project"))) : list[0];
  const library = useAsync(
    () => (project ? api.get<Package[]>(root(project.id) + "/solutions") : Promise.resolve([])),
    [project?.id],
  );
  const m = library.data?.find((p) => p.manifest.key === params.get("setor"))?.manifest;
  return (
    <Page
      title={m ? "Mirante " + m.name : "Soluções setoriais"}
      subtitle={
        m ? m.description : "Explore dados do Brasil, configure unidades e simule decisões por setor."
      }
      actions={
        <div className="row gap wrap">
          {params.has("setor") && <Link to={project ? url(project.id) : "/solucoes"}>Biblioteca</Link>}
          <select
            aria-label="Projeto"
            value={project?.id || ""}
            onChange={(e) => setParams({ project: e.target.value })}
          >
            {!project && <option value="">Selecione</option>}
            {list.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </select>
        </div>
      }
    >
      <ErrorBox error={projects.error || library.error} />
      <div className="studio stack sectors" key={String(project?.id) + m?.key}>
        {projects.loading || library.loading ? (
          <Loading />
        ) : !project ? (
          <Empty>Escolha um projeto disponível.</Empty>
        ) : m ? (
          <Sector project={project} m={m} />
        ) : params.has("setor") ? (
          <Empty>Solução indisponível neste projeto.</Empty>
        ) : (
          <Library project={project} list={library.data || []} reload={library.reload} />
        )}
      </div>
    </Page>
  );
}
