import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { api } from "../lib/api";
import type { Project, Projects } from "../lib/cases";
import { useAsync } from "../lib/hooks";
import { Button, Card, ErrorBox } from "./ui";

function Members({ project, reload }: { project: Project; reload: () => Promise<void> }) {
  const [username, setUsername] = useState("");
  const [role, setRole] = useState("viewer");
  const [error, setError] = useState<string>();
  const path = `/projects/${project.id}/members`;
  const update = async (remove?: string) => {
    setError(undefined);
    try {
      if (remove) await api.del(`${path}/${encodeURIComponent(remove)}`);
      else await api.put(path, { username: username.trim(), role });
      setUsername("");
      await reload();
    } catch (e) {
      setError(String(e));
    }
  };
  return (
    <div className="stack">
      <ErrorBox error={error} />
      <form className="row wrap gap" onSubmit={(e) => { e.preventDefault(); update(); }}>
        <input required maxLength={120} aria-label="Usuário do Keycloak" placeholder="Usuário do Keycloak"
          value={username} onChange={(e) => setUsername(e.target.value)} />
        <select aria-label="Papel no projeto" value={role} onChange={(e) => setRole(e.target.value)}>
          <option value="viewer">Leitor</option><option value="analyst">Analista</option>
        </select>
        <Button type="submit" disabled={!username.trim()}>Salvar acesso</Button>
      </form>
      {project.members?.map((member) => (
        <div key={member.username} className="row gap">
          {member.username} · {member.role === "viewer" ? "Leitor" : "Analista"}
          <Button small variant="danger" onClick={() => update(member.username)}>Revogar</Button>
        </div>
      ))}
    </div>
  );
}

export default function ProjectSettings() {
  const projects = useAsync(() => api.get<Projects>("/projects"));
  const [name, setName] = useState("");
  const [demo, setDemo] = useState(false);
  const [uf, setUf] = useState("");
  const [referenceDate, setReferenceDate] = useState("");
  const [error, setError] = useState<string>();
  const [busy, setBusy] = useState(false);
  const [selected, setSelected] = useState<number>();
  const list = projects.data?.projects ?? [];
  const project = list.find((p) => p.id === selected) ?? list[0];
  const create = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(undefined);
    try {
      const item = await api.post<Project>("/projects", {
        name: name.trim(), demo, uf: demo ? null : uf || null, reference_date: demo ? null : referenceDate || null,
      });
      setSelected(item.id);
      setName("");
      setDemo(false);
      await projects.reload();
    } catch (err) {
      setError(String(err));
    } finally {
      setBusy(false);
    }
  };
  return (
    <Card title="Projetos de triagem">
      <div className="stack">
        <ErrorBox error={error || projects.error} />
        <div className="muted small">Os dados públicos são compartilhados. Os membros têm acesso aos casos, comentários, exportações e resumos do projeto. O papel global limita as ações de cada membro.</div>
        <form className="project-form row wrap gap" onSubmit={create}>
          <label>Nome do projeto<input required value={name} maxLength={120} onChange={(e) => setName(e.target.value)} /></label>
          <label className="inline"><input type="checkbox" checked={demo} onChange={(e) => setDemo(e.target.checked)} /> Simulação de Belo Monte</label>
          {!demo && <>
            <label>UF da usina<input placeholder="Todas" maxLength={2} size={6} value={uf} onChange={(e) => setUf(e.target.value.toUpperCase())} /></label>
            <label>Data final do histórico (opcional)<input type="date" value={referenceDate} onChange={(e) => setReferenceDate(e.target.value)} /></label>
          </>}
          <Button disabled={!name.trim() || busy} variant="primary" type="submit">Criar projeto</Button>
        </form>
        {project && <>
          <div className="row wrap gap">
            <select aria-label="Gerenciar projeto" value={project.id} onChange={(e) => setSelected(Number(e.target.value))}>
              {list.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
            </select>
            <span>{project.uf || "Brasil"} · {project.demo ? "Simulação" : project.reference_date || "Monitoramento contínuo"}</span>
            <Link to={`/atlas?project=${project.id}`}>Abrir triagem</Link>
          </div>
          <Members key={project.id} project={project} reload={projects.reload} />
        </>}
      </div>
    </Card>
  );
}
