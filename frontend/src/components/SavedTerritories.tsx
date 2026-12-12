import { useState, type FormEvent } from "react";
import { Bookmark, Trash2 } from "lucide-react";
import { Link } from "react-router-dom";
import { api } from "../lib/api";
import { useAsync } from "../lib/hooks";
import type { Project } from "../lib/cases";
import type { View } from "../lib/operations";
import { Button, ErrorBox } from "./ui";

type Scope = Record<string, string | number>;

export default function SavedTerritories({ project, scope, open }: {
  project: Project; scope: Scope; open: (scope: Scope) => void;
}) {
  const path = `/projects/${project.id}/views`;
  const views = useAsync(() => api.get<View<Scope>[]>(path, { kind: "territory" }), [path]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [adding, setAdding] = useState(false);
  const [preferred, setPreferred] = useState<number>();
  const matches = views.data?.filter((v) => ["kind", "uf", "start", "end", "days"].every(
    (k) => String(v.items[0][k] || "") === String(scope[k] || "")
  ));
  const selected = matches?.find((v) => v.id === preferred) ?? matches?.[0];
  async function change(update: () => Promise<unknown>) {
    setBusy(true);
    setError("");
    try { await update(); await views.reload(); setAdding(false); }
    catch (e) { setError(String(e)); } finally { setBusy(false); }
  }
  function save(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    change(async () => {
      const result = await api.post<View<Scope>>(path, {
        name: form.get("name"), kind: "territory", items: [scope], shared: form.has("shared"),
      });
      setPreferred(result.id);
    });
  }
  return <>
    <select aria-label="Recorte salvo" value={selected?.id ?? ""} onChange={(e) => {
      const found = views.data?.find((v) => v.id === +e.target.value);
      if (found) { setPreferred(found.id); setAdding(false); open(found.items[0]); }
    }} disabled={!views.data?.length || busy}>
      <option value="" disabled>Recortes salvos ({views.data?.length ?? 0})</option>
      {views.data?.map((v) => <option value={v.id} key={v.id}>{v.name} · {v.shared ? "Equipe" : "Pessoal"}</option>)}
    </select>
    <Button small onClick={() => setAdding(!adding)} disabled={busy}><Bookmark size={14} />{adding ? "Cancelar" : "Salvar recorte"}</Button>
    {selected?.can_edit && <Button small title="Excluir recorte" onClick={() => {
      if (confirm(`Excluir o recorte “${selected.name}”?`)) change(() => api.del(`${path}/${selected.id}?version=${selected.version}`));
    }} disabled={busy}><Trash2 size={14} />Excluir</Button>}
    <Link className="small" to={`/atlas?project=${project.id}`}>Triagem do projeto</Link>
    {adding && <form className="row gap wrap save-region" onSubmit={save}>
      <input name="name" aria-label="Nome do recorte" placeholder="Nome do recorte" required maxLength={100} />
      {project.can_edit && <label className="inline"><input type="checkbox" name="shared" />Compartilhar com o projeto</label>}
      <Button type="submit" variant="primary" disabled={busy}>Salvar filtros aplicados</Button>
      <span className="small muted">O recorte consulta os dados disponíveis sempre que for aberto.</span>
    </form>}
    <ErrorBox error={error || views.error} />
  </>;
}
