import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { MapPin, Plus } from "lucide-react";
import { api } from "../lib/api";
import { useAsync } from "../lib/hooks";
import type { Project } from "../lib/cases";
import { link, root, type Facility } from "../lib/studio";
import { Badge, Button, Card, Empty, ErrorBox, Loading } from "./ui";
import TerritoryMap from "./TerritoryMap";

export function useStates() {
  return useAsync(() => api.get<{ states: Record<string, string> }>("/atlas/states"));
}

export function Registry({ project, compact = false }: { project: Project; compact?: boolean }) {
  const url = root(project.id) + "/facilities";
  const data = useAsync(() => api.get<Facility[]>(url), [url]);
  const states = useStates();
  const [form, setForm] = useState<Facility | "new">();
  const current = form === "new" ? undefined : form;
  const [uf, setUf] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const list = data.data ?? [];
  const companies = list.filter((f) => f.kind === "company");
  const shown = list.filter((f) => !uf || f.uf === uf);
  const counts: Record<string, number> = {};
  for (const f of list) counts[f.uf] = (counts[f.uf] ?? 0) + 1;
  async function mutate(task: () => Promise<unknown>) {
    setBusy(true);
    setError("");
    try {
      await task();
      setForm(undefined);
      setUf("");
      await data.reload();
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }
  function save(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    const profile = {
      ...Object.fromEntries(f),
      kind: current?.kind ?? f.get("kind"),
      company: f.get("company") ? Number(f.get("company")) : null,
    };
    mutate(() =>
      current ? api.put(`${url}/${current.id}?version=${current.version}`, profile) : api.post(url, profile),
    );
  }
  const [kind, setKind] = useState("company");
  return (
    <div className="stack">
      <div className="row spread gap wrap">
        <span className="small muted">
          {companies.length} empresas · {list.length - companies.length} ativos · {project.name}
        </span>
        {project.can_edit && !form && (
          <Button
            small
            variant="primary"
            onClick={() => {
              setKind("company");
              setForm("new");
            }}
          >
            <Plus size={14} />
            Novo cadastro
          </Button>
        )}
      </div>
      <ErrorBox error={data.error || states.error || error} />
      {form && (
        <Card title={current ? "Editar cadastro" : "Cadastro do projeto"}>
          <form onSubmit={save} className="stack studio-form">
            <div className="grid g2">
              <label>
                Tipo de cadastro
                <select name="kind" value={kind} disabled={!!current} onChange={(e) => setKind(e.target.value)}>
                  <option value="company">Empresa</option>
                  <option value="asset">Ativo</option>
                </select>
              </label>
              <label>
                Nome do cadastro
                <input
                  required
                  name="name"
                  maxLength={120}
                  defaultValue={current?.name}
                  placeholder="Ex. Cooperativa do Norte"
                />
              </label>
              <label>
                UF do cadastro
                <select name="uf" defaultValue={current?.uf || uf || project.uf || ""} required>
                  <option value="">Selecione</option>
                  {Object.entries(states.data?.states ?? {}).map(([code, name]) => (
                    <option key={code} value={code}>
                      {code} · {name}
                    </option>
                  ))}
                </select>
              </label>
              {kind === "asset" && (
                <label>
                  Empresa vinculada
                  <select name="company" defaultValue={current?.company ?? ""}>
                    <option value="">Sem vínculo</option>
                    {companies.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.name}
                      </option>
                    ))}
                  </select>
                </label>
              )}
              <label>
                Raio de cobertura (km)
                <input
                  name="radius"
                  type="number"
                  min="0.01"
                  max="2000"
                  step="any"
                  required
                  defaultValue={current?.radius ?? 50}
                />
              </label>
              <label>
                Latitude
                <input
                  type="number"
                  step="any"
                  min="-90"
                  max="90"
                  required
                  name="lat"
                  placeholder="-3.20"
                  defaultValue={current?.lat}
                />
              </label>
              <label>
                Longitude
                <input
                  type="number"
                  step="any"
                  min="-180"
                  max="180"
                  required
                  name="lon"
                  placeholder="-51.70"
                  defaultValue={current?.lon}
                />
              </label>
            </div>
            <label>
              Capacidade operacional
              <textarea
                name="capacity"
                maxLength={400}
                rows={2}
                placeholder="Ex. duas equipes de manutenção, atendimento em até 24 h"
                defaultValue={current?.capacity}
              />
            </label>
            <div className="row gap wrap">
              <Button type="submit" variant="primary" disabled={busy}>
                Salvar cadastro
              </Button>
              <Button disabled={busy} onClick={() => setForm(undefined)}>
                Cancelar
              </Button>
            </div>
          </form>
        </Card>
      )}
      <div className={!compact ? "territory-grid" : "stack"}>
        {!compact && (
          <Card
            title="Cobertura por UF"
            extra={
              uf && (
                <Button small onClick={() => setUf("")}>
                  Ver Brasil
                </Button>
              )
            }
          >
            <TerritoryMap
              uf={uf}
              select={setUf}
              values={counts}
              points={shown.map((f) => [f.lon, f.lat])}
              format={String}
              legend="Cadastros"
              zoom
            />
            <p className="small muted">
              A cor indica cadastros por UF. O monitor usa a distância em linha reta ao ponto informado.
            </p>
          </Card>
        )}
        <div className="stack">
          {data.loading && <Loading />}
          {!shown.length && !data.loading && <Empty>Nenhum cadastro {uf ? "nesta UF" : "neste projeto"}.</Empty>}
          {shown.map((f) => (
            <Card
              key={f.id}
              title={f.name}
              extra={
                <Badge>
                  {f.kind === "asset" ? "Ativo" : "Empresa"} · {f.uf}
                </Badge>
              }
            >
              <div className="stack">
                {f.company && <span>{companies.find((c) => c.id === f.company)?.name}</span>}
                <div className="row gap small">
                  <MapPin size={14} />
                  {f.lat}, {f.lon} · Raio de {f.radius} km
                </div>
                {f.capacity && <span className="muted">{f.capacity}</span>}
                {project.can_edit && !form && (
                  <div className="row gap wrap">
                    <Link className="btn btn-sm" to={link(project.id, `&new=1&facility=${f.id}&kind=fire&days=7`)}>
                      Monitorar área
                    </Link>
                    <Button
                      small
                      onClick={() => {
                        setKind(f.kind);
                        setForm(f);
                      }}
                    >
                      Editar
                    </Button>
                    <Button
                      small
                      disabled={busy}
                      onClick={() => {
                        if (confirm(`Excluir “${f.name}”?`))
                          mutate(() => api.del(`${url}/${f.id}?version=${f.version}`));
                      }}
                    >
                      Excluir
                    </Button>
                  </div>
                )}
              </div>
            </Card>
          ))}
        </div>
      </div>
    </div>
  );
}
