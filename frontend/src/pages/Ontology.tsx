import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Plus, Save } from "lucide-react";
import { api } from "../lib/api";
import { useAsync, useCanAnalyze, useIsAdmin } from "../lib/hooks";
import type { EntitySummary, EntityType } from "../lib/types";
import { Badge, Button, Card, ErrorBox, Loading, Page } from "../components/ui";

import { TypeDesigner, Relations } from "../components/OntologyDesigner";

function EntityForm({ type, onCreated }: { type: EntityType; onCreated: () => void }) {
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [lat, setLat] = useState("");
  const [lon, setLon] = useState("");
  const [props, setProps] = useState<Record<string, string>>({});
  const [error, setError] = useState<string>();
  const submit = async () => {
    setError(undefined);
    try {
      await api.post("/entities", {
        type: type.key, name, description, properties: Object.fromEntries(Object.entries(props).filter(([, v]) => v !== "")),
        lat: lat ? +lat : null, lon: lon ? +lon : null,
      });
      setName(""); setDescription(""); setProps({}); setLat(""); setLon("");
      onCreated();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  };
  return (
    <div className="stack">
      <ErrorBox error={error} />
      <div className="grid g2">
        <label>Nome *<input value={name} onChange={(e) => setName(e.target.value)} /></label>
        <label>Descrição<input value={description} onChange={(e) => setDescription(e.target.value)} /></label>
        {Object.entries(type.properties_schema).map(([k, spec]) => (
          <label key={k}>
            {spec.label ?? k}{spec.required ? " *" : ""} <span className="muted">({spec.type}{spec.unit ? `, ${spec.unit}` : ""})</span>
            <input value={props[k] ?? ""} onChange={(e) => setProps({ ...props, [k]: e.target.value })} />
          </label>
        ))}
        <label>Latitude<input value={lat} onChange={(e) => setLat(e.target.value)} placeholder="-15.79" /></label>
        <label>Longitude<input value={lon} onChange={(e) => setLon(e.target.value)} placeholder="-47.88" /></label>
      </div>
      <div><Button variant="primary" onClick={submit} disabled={!name}><Plus size={14} /> Criar {type.label}</Button></div>
    </div>
  );
}

function TypeEditor({ type, onSaved }: { type: EntityType; onSaved: () => void }) {
  const admin = useIsAdmin();
  const [json, setJson] = useState(JSON.stringify({ properties_schema: type.properties_schema, actions: type.actions }, null, 2));
  const [error, setError] = useState<string>();
  useEffect(() => setJson(JSON.stringify({ properties_schema: type.properties_schema, actions: type.actions }, null, 2)), [type]);
  const save = async () => {
    setError(undefined);
    try {
      const parsed = JSON.parse(json);
      await api.put(`/ontology/types/${type.key}`, { key: type.key, label: type.label, description: type.description, icon: type.icon, color: type.color, ...parsed });
      onSaved();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  };
  return (
    <div className="stack">
      <ErrorBox error={error} />
      <textarea readOnly={!admin} className="mono" rows={12} value={json} onChange={(e) => setJson(e.target.value)} />
      {admin && <div><Button onClick={save}><Save size={14} /> Salvar esquema (admin)</Button></div>}
      <span className="muted small">Ações disponíveis: calcular_risco, ativos_proximos, impacto_interrupcao, resumo_indicadores.</span>
    </div>
  );
}

export default function Ontology() {
  const canAnalyze = useCanAnalyze();
  const admin = useIsAdmin();
  const [editor, setEditor] = useState<"create" | "edit" | "links">();
  const types = useAsync(() => api.get<EntityType[]>("/ontology/types"), []);
  const kinds = useAsync(() => api.get<Record<string, string>>("/ontology/relation-kinds"), []);
  const [sel, setSel] = useState<string>("usina");
  const [q, setQ] = useState("");
  const [page, setPage] = useState(0);
  const [tab, setTab] = useState<"entities" | "new" | "schema">("entities");
  const list = useAsync(() => api.get<{ total: number; items: EntitySummary[] }>("/entities", { type: sel, q, limit: 25, offset: page * 25 }), [sel, q, page]);
  const type = types.data?.find((t) => t.key === sel);

  return (
    <Page title="Editor de ontologia" subtitle="Tipos, propriedades, relações e ações do catálogo compartilhado." actions={<div className="row wrap gap">
      {admin && <Button variant="primary" onClick={()=>setEditor("create")}><Plus size={15}/>Criar tipo</Button>}
      {admin && type && <Button onClick={()=>setEditor("edit")}>Editar tipo</Button>}
      <Link to="/nucleo/continuidade">Objetos de continuidade por projeto</Link>
      <Button onClick={()=>setEditor("links")}>Relações</Button>
    </div>}>
      {editor === "links" && types.data && <Relations types={types.data} kinds={kinds.data || {}} selected={sel} refresh={kinds.reload} close={()=>setEditor(undefined)} />}
      {admin && (editor==="create" || (editor==="edit" && type)) && <TypeDesigner key={editor+sel} current={editor==="edit"?type:undefined} close={()=>setEditor(undefined)}
         saved={key=>{setEditor(undefined);setSel(key);setPage(0);setQ("");setTab("entities");types.reload();list.reload();}}/>}
      <div className="grid editor-grid">
        <div className="stack">
          <Card title="Tipos de entidade">
            {types.loading ? <Loading /> : (
              <div className="list">
                {types.data?.map((t) => (
                  <div key={t.key} className="list-item" style={{ cursor: "pointer" }} onClick={() => { setSel(t.key); setPage(0); setQ(""); setEditor(undefined); }}>
                    <span className="row gap-sm" style={{ color: sel === t.key ? "var(--accent)" : undefined }}>
                      <span className="legend-dot" style={{ background: t.color }} /> {t.label}
                    </span>
                    <span className="muted small">{t.count}</span>
                  </div>
                ))}
              </div>
            )}
          </Card>
          <Card title="Tipos de relação">
            <div className="stack" style={{ gap: 4 }}>
              {kinds.data && Object.entries(kinds.data).map(([k, v]) => <span key={k} className="small"><code>{k}</code> <span className="muted">{v}</span></span>)}
            </div>
          </Card>
        </div>
        {type && (
          <Card title={<span className="row gap-sm">{type.label} <Badge color={type.color}>{type.key}</Badge></span>}>
            <p className="muted" style={{ marginTop: 0 }}>{type.description}</p>
            <div className="tabs" style={{ marginBottom: 12 }}>
              {(["entities", "new", "schema"] as const).filter((t) => canAnalyze || t !== "new").map((t) => (
                <button key={t} className={`tab${tab === t ? " active" : ""}`} onClick={() => setTab(t)}>
                  {t === "entities" ? `Entidades (${type.count})` : t === "new" ? "Nova entidade" : "Esquema e ações"}
                </button>
              ))}
            </div>
            {tab === "entities" && (
              <div className="stack">
                <input value={q} onChange={(e) => { setQ(e.target.value); setPage(0); }} placeholder="Filtrar…" />
                {list.loading && !list.data ? <Loading /> : (
                  <div className="table-wrap">
                    <table>
                      <thead><tr><th>Nome</th><th>Id</th><th>Propriedades</th><th>Fonte</th></tr></thead>
                      <tbody>
                        {list.data?.items.map((e) => (
                          <tr key={e.id}>
                            <td><Link to={`/entity/${encodeURIComponent(e.id)}`}>{e.name}</Link></td>
                            <td className="muted">{e.id}</td>
                            <td className="muted">{Object.entries(e.properties).filter(([, v]) => typeof v !== "object").slice(0, 3).map(([k, v]) => `${k}: ${v}`).join(" · ")}</td>
                            <td><Badge>{e.source}</Badge></td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
                <div className="row gap">
                  <Button small disabled={page === 0} onClick={() => setPage(page - 1)}>Anterior</Button>
                  <span className="muted small">{list.data ? `${page * 25 + 1}–${Math.min((page + 1) * 25, list.data.total)} de ${list.data.total}` : ""}</span>
                  <Button small disabled={!list.data || (page + 1) * 25 >= list.data.total} onClick={() => setPage(page + 1)}>Próxima</Button>
                </div>
              </div>
            )}
            {tab === "new" && <EntityForm key={sel} type={type} onCreated={() => { list.reload(); types.reload(); setTab("entities"); }} />}
            {tab === "schema" && <TypeEditor type={type} onSaved={types.reload} />}
          </Card>
        )}
      </div>
    </Page>
  );
}
