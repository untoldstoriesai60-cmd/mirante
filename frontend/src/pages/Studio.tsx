import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Plus } from "lucide-react";
import { api } from "../lib/api";
import { useAsync } from "../lib/hooks";
import { EVENT_LABELS, fmtDate } from "../lib/format";
import { statuses, type CaseRow, type Project, type Projects } from "../lib/cases";
import type { Editor } from "../lib/operations";
import { root } from "../lib/studio";
import ViewEditor, { ItemButtons } from "../components/ViewEditor";
import { TwinBlock } from "../components/TwinPanel";
import type { Package } from "../lib/solutions";
import { Registry, useStates } from "../components/Facilities";
import { Monitors } from "../components/Monitors";
import { Button, Card, Empty, ErrorBox, Loading, Page } from "../components/ui";
import "./studio.css";

const parts = {
  twins: "Gêmeos digitais",
  intro: "Instruções",
  alerts: "Fila de alertas",
  facilities: "Cadastro de ativos",
  events: "Consulta de eventos",
  cases: "Casos do projeto",
  documents: "Analisar documento",
  contracts: "Contratações públicas",
};
type Part = keyof typeof parts;
interface Block {
  type: Part;
  title?: string;
  text?: string;
  wide?: boolean;
  kind?: string;
  uf?: string;
  sector?: string;
}
const templates: Record<string, Block[]> = {
  "Operação territorial": [
    { type: "intro", text: "Confira as mudanças no território e registre sua decisão nos alertas.", wide: true },
    { type: "alerts", wide: true },
    { type: "events", kind: "fire" },
    { type: "cases" },
  ],
  "Pregões e contratos": [
    { type: "events", kind: "bid", wide: true },
    { type: "documents" },
    { type: "contracts" },
    { type: "alerts", wide: true },
  ],
  "Carteira de ativos": [
    { type: "facilities", wide: true },
    { type: "alerts", wide: true },
  ],
};

function Cases({ id }: { id: number }) {
  const data = useAsync(() => api.get<CaseRow[]>(root(id) + "/cases"), [id], 30000);
  return (
    <div className="stack">
      <ErrorBox error={data.error} />
      {data.data?.slice(0, 6).map((c) => (
        <Link key={c.id} to={`/cases/${c.id}`}>
          {c.asset_name} · {statuses[c.status]}
        </Link>
      ))}
      {data.data?.length === 0 && <Empty>Sem casos neste projeto.</Empty>}
      <Link to={`/atlas?project=${id}`}>Abrir triagem</Link>
    </div>
  );
}

function Events({ block, id }: { block: Block; id: number }) {
  const scope = new URLSearchParams({ project: String(id) });
  if (block.uf) scope.set("uf", block.uf);
  if (block.kind) scope.set("kind", block.kind);
  const feed = useAsync(
    () =>
      api.get<{ total: number; items: { id: string; at: string; title: string }[] }>(`/atlas/timeline?${scope}`),
    [scope.toString()],
    60000,
  );
  return (
    <div className="stack">
      <ErrorBox error={feed.error} />
      {feed.data?.items.slice(0, 5).map((item) => (
        <div key={item.id} className="small">
          <span className="muted">{fmtDate(item.at)} · </span>
          {item.title}
        </div>
      ))}
      <Link to={`/atlas/linha-do-tempo?${scope}`}>Explorar {feed.data?.total ?? ""} eventos</Link>
    </div>
  );
}

function PartView({ block, project }: { block: Block; project: Project }) {
  switch (block.type) {
    case "twins":
      return <TwinBlock sector={block.sector || "saude"} project={project} />;
    case "intro":
      return <p style={{ whiteSpace: "pre-wrap" }}>{block.text}</p>;
    case "alerts":
      return <Monitors project={project} compact />;
    case "facilities":
      return <Registry project={project} compact />;
    case "events":
      return <Events block={block} id={project.id} />;
    case "cases":
      return <Cases id={project.id} />;
    case "documents":
      return (
        <Link className="btn" to="/ia/documentos">
          Ler PDF e conferir trechos
        </Link>
      );
    case "contracts":
      return (
        <Link className="btn" to="/nucleo/contratos">
          Consultar painel do PNCP
        </Link>
      );
  }
}

function Builder({ project, editor }: { project: Project; editor: Editor<Block> }) {
  const { items, change, editing } = editor;
  const [preview, setPreview] = useState(false);
  const states = useStates();
  const library = useAsync(() => api.get<Package[]>(root(project.id)+"/solutions"),[project.id]);
  const patch = (i: number, fields: Partial<Block>) =>
    change(items.map((b, n) => (n === i ? { ...b, ...fields } : b)));
  const design = editing && !preview;
  return (
    <div className="stack">
      {editing && (
        <Card
          title="Construtor de aplicativos"
          extra={
            <Button small onClick={() => setPreview(!preview)}>
              {preview ? "Voltar à edição" : "Pré-visualizar"}
            </Button>
          }
        >
          {design ? (
            <div className="stack">
              <div className="row gap wrap">
                <span className="small muted">Começar com modelo</span>
                {Object.entries(templates).map(([k, blocks]) => (
                  <Button
                    key={k}
                    small
                    onClick={() => {
                      if (!items.length || confirm("Substituir os blocos em edição por este modelo?"))
                        change(blocks);
                    }}
                  >
                    {k}
                  </Button>
                ))}
              </div>
              <div className="row wrap gap">
                {Object.entries(parts).map(([key, label]) => (
                  <Button
                    key={key}
                    small
                    disabled={items.length >= 12}
                    onClick={() => change([...items, { type: key as Part, ...(key==="twins"?{sector:"saude"}:{}) }])}
                  >
                    <Plus size={12} />
                    {label}
                  </Button>
                ))}
              </div>
              <span className="small muted">
                {items.length}/12 blocos · Os dados e permissões seguem o projeto.
              </span>
            </div>
          ) : (
            <span>Prévia com dados atuais. Salve para usar as ações.</span>
          )}
        </Card>
      )}
      <div className="grid g2 app-blocks" inert={editing && preview}>
        {items.map((b, i) => (
          <Card
            key={i + "-" + b.type}
            className={b.wide ? "span2" : ""}
            title={design ? parts[b.type] : b.title || parts[b.type]}
            extra={design && <ItemButtons editor={editor} index={i} />}
          >
            {design ? (
              <div className="stack studio-form">
                <label>
                  Título do bloco
                  <input
                    value={b.title ?? ""}
                    placeholder={parts[b.type]}
                    maxLength={100}
                    onChange={(e) => patch(i, { title: e.target.value })}
                  />
                </label>
                {b.type === "intro" && (
                  <label>
                    Texto
                    <textarea
                      maxLength={800}
                      rows={3}
                      value={b.text ?? ""}
                      onChange={(e) => patch(i, { text: e.target.value })}
                    />
                  </label>
                )}
                {b.type === "twins" && <label>Solução<select value={b.sector||""} onChange={e=>patch(i,{sector:e.target.value})}>
                  {library.data?.map(({manifest})=><option key={manifest.key} value={manifest.key}>{manifest.name}</option>)}
                </select></label>}
                {b.type === "events" && (
                  <div className="grid g2">
                    <label>
                      Tipo
                      <select value={b.kind ?? ""} onChange={(e) => patch(i, { kind: e.target.value })}>
                        <option value="">Todos</option>
                        {Object.entries(EVENT_LABELS).map(([k, v]) => (
                          <option key={k} value={k}>
                            {v}
                          </option>
                        ))}
                      </select>
                    </label>
                    <label>
                      UF
                      <select value={b.uf ?? ""} onChange={(e) => patch(i, { uf: e.target.value })}>
                        <option value="">Todas</option>
                        {Object.keys(states.data?.states ?? {}).map((k) => (
                          <option key={k}>{k}</option>
                        ))}
                      </select>
                    </label>
                  </div>
                )}
                <label className="inline">
                  <input
                    type="checkbox"
                    checked={!!b.wide}
                    onChange={(e) => patch(i, { wide: e.target.checked })}
                  />
                  Largura total
                </label>
              </div>
            ) : (
              <PartView block={b} project={project} />
            )}
          </Card>
        ))}
      </div>
    </div>
  );
}

const modes = {
  facilities: [
    "Empresas e ativos",
    "Registre capacidade e cobertura geográfica. Somente membros do projeto acessam estes cadastros.",
  ],
  watches: [
    "Monitores",
    "Acompanhe mudanças em eventos, territórios e indicadores. Compare versões e revise os alertas.",
  ],
  apps: ["Aplicativos", "Combine consultas, cadastros e ações em uma página de trabalho do projeto."],
};
export default function Studio({ mode }: { mode: keyof typeof modes }) {
  const [params, setParams] = useSearchParams();
  const projects = useAsync(() => api.get<Projects>("/projects"));
  const list = projects.data?.projects ?? [];
  const project = params.has("project") ? list.find((p) => p.id === Number(params.get("project"))) : list[0];
  return (
    <Page
      title={modes[mode][0]}
      subtitle={modes[mode][1]}
      actions={
        !!list.length && (
          <select
            aria-label="Projeto"
            value={project?.id ?? ""}
            onChange={(e) => {
            const next = new URLSearchParams(mode === "watches" ? params : undefined);
            next.set("project", e.target.value);
            next.delete("facility");
            setParams(next);
          }}
          >
            {!project && <option value="">Selecione um projeto</option>}
            {list.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </select>
        )
      }
    >
      <ErrorBox error={projects.error} />
      {projects.loading ? (
        <Loading />
      ) : !project ? (
        <Empty>Escolha um projeto disponível.</Empty>
      ) : (
        <div key={mode + project.id} className="studio">
          {mode === "watches" ? (
            <Monitors project={project} />
          ) : mode === "facilities" ? (
            <Registry project={project} />
          ) : (
            <ViewEditor<Block> kind="application" project={project} initial={templates["Operação territorial"]}>
              {(editor) => <Builder project={project} editor={editor} />}
            </ViewEditor>
          )}
        </div>
      )}
    </Page>
  );
}
