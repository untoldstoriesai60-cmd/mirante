import { useState, type ReactNode } from "react";
import { useSearchParams } from "react-router-dom";
import { ArrowDown, ArrowUp, Play, Plus, Save, Trash2 } from "lucide-react";
import ViewTemplate from "./ViewTemplate";
import { api } from "../lib/api";
import type { Project } from "../lib/cases";
import { useAsync } from "../lib/hooks";
import { move, type Editor, type View, type ViewKind } from "../lib/operations";
import { Button, Empty, ErrorBox, Loading } from "./ui";

export function ItemButtons<T>({ editor, index }: { editor: Editor<T>; index: number }) {
  const { items, change } = editor;
  return <div className="row gap-sm">
    <Button small title="Mover para cima" disabled={index === 0} onClick={() => change(move(items, index, index - 1))}><ArrowUp size={13} /></Button>
    <Button small title="Mover para baixo" disabled={index === items.length - 1} onClick={() => change(move(items, index, index + 1))}><ArrowDown size={13} /></Button>
    <Button small title="Remover bloco" onClick={() => change(items.filter((_, i) => i !== index))}><Trash2 size={13} /></Button>
  </div>;
}

interface Props<T> {
  kind: ViewKind; project: Project; initial: T[];
  children: (editor: Editor<T>) => ReactNode; onRun?: () => void;
}

export default function ViewEditor<T>({ kind, project, initial, children, onRun }: Props<T>) {
  const root = `/projects/${project.id}`;
  const views = useAsync(() => api.get<View<T>[]>(root + "/views", { kind }), [project.id, kind]);
  if (views.error) return <ErrorBox error={views.error} />;
  if (!views.data) return <Loading />;
  if (kind === "pipeline" && !views.data.length && !project.can_edit) return <Empty>Nenhum pipeline neste projeto.</Empty>;
  return <EditorForm kind={kind} project={project} initial={initial} onRun={onRun} views={views.data} reload={views.reload}>{children}</EditorForm>;
}

function EditorForm<T>({ kind, project, initial, children, onRun, views, reload }: Props<T> & {
  views: View<T>[]; reload: () => Promise<void>;
}) {
  const root = `/projects/${project.id}`;
  const pipeline = kind === "pipeline";
  const app = kind === "application";
  const label = app ? "aplicativo" : pipeline ? "pipeline" : "painel";
  const defaultName = app ? "Central de trabalho" : pipeline ? "Triagem assistida" : "Visão geral";
  const [params, setParams] = useSearchParams();
  const requested = params.get("view");
  const [view, setView] = useState<View<T> | undefined>(
    requested ? views.find((v) => v.id === Number(requested)) : views[0]
  );
  const [items, setItems] = useState<T[]>(view?.items ?? initial);
  const [name, setName] = useState(view?.name ?? defaultName);
  const [shared, setShared] = useState(view?.shared ?? pipeline);
  const [editing, setEditing] = useState(!view);
  const [error, setError] = useState<string>();
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");

  function open(v?: View<T>) {
    if (v || requested) {
      const next = new URLSearchParams(params);
      if (v) next.set("view", String(v.id));
      else next.delete("view");
      setParams(next, { replace: true });
    }
    setView(v);
    setItems(v?.items ?? initial);
    setName(v?.name ?? defaultName);
    setShared(v?.shared ?? pipeline);
    setEditing(!v);
    setError(undefined);
    setNotice("");
  }

  async function act(action: "save" | "run" | "delete") {
    if (action === "delete" && !confirm(`Excluir ${label} “${name}”?`)) return;
    setBusy(true);
    setError(undefined);
    setNotice("");
    try {
      if (action === "run" && view) {
        await api.post(`${root}/pipelines/${view.id}/run?version=${view.version}`);
        onRun?.();
      } else if (action === "delete" && view) {
        await api.del(`${root}/views/${view.id}?version=${view.version}`);
        open(views.find((v) => v.id !== view.id));
        await reload();
      } else {
        const body = { name, shared, items, kind, version: view?.version };
        const saved = view ? await api.put<View<T>>(`${root}/views/${view.id}`, body) :
          await api.post<View<T>>(root + "/views", body);
        open(saved);
        setNotice("Alterações salvas");
        await reload();
      }
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }

  if (requested && !view) return <div className="stack">
    <Empty>Configuração indisponível neste projeto.</Empty>
    <Button onClick={() => open(views[0])}>Ver configurações disponíveis</Button>
  </div>;
  return <div className="stack">
    <div className="row gap wrap view-bar">
      {editing ? <>
        <label className="grow">Nome do {label}<input value={name} maxLength={100} onChange={(e) => setName(e.target.value)} /></label>
        {!pipeline && project.can_edit && <label className="inline"><input type="checkbox" checked={shared}
          onChange={(e) => setShared(e.target.checked)} /> Compartilhar com o projeto</label>}
        <Button variant="primary" disabled={busy || !items.length || !name.trim()} onClick={() => act("save")}><Save size={14} /> Salvar {label}</Button>
        {(view || views.length > 0) && <Button disabled={busy} onClick={() => open(view ?? views[0])}>Cancelar</Button>}
      </> : <>
        <select className="grow" aria-label={app ? "Aplicativo salvo" : pipeline ? "Pipeline salvo" : "Painel salvo"} value={view?.id}
          onChange={(e) => open(views.find((v) => v.id === +e.target.value))}>
          {views.map((v) => <option key={v.id} value={v.id}>{v.name} · {v.shared ? v.owner : "Privado"}</option>)}
        </select>
        {(!pipeline || project.can_edit) && <Button onClick={() => open()}><Plus size={14} /> Novo {label}</Button>}
        {view?.can_edit && <Button onClick={() => setEditing(true)}>Editar</Button>}
        {view?.can_edit && <Button disabled={busy} title={`Excluir ${label}`} onClick={() => act("delete")}><Trash2 size={14} /></Button>}
        {pipeline && project.can_edit && <Button disabled={busy} variant="primary" onClick={() => act("run")}><Play size={14} /> Executar pipeline</Button>}
      </>}
    </div>
    <ErrorBox error={error} />
    {notice && <span className="small" role="status">{notice}</span>}
    {(!pipeline || project.can_edit) && <ViewTemplate key={root + "/" + kind + "/" + (view?.id ?? "new")} root={root} view={view} kind={kind}
      saved={async (copy) => { await reload(); open(copy); setNotice("Cópia criada"); }} />}
    {children({ items, change: setItems, editing })}
  </div>;
}
