import { useState } from "react";
import { Link } from "react-router-dom";
import { ArrowRight, Plus, Save } from "lucide-react";
import { api } from "../lib/api";
import { download } from "../lib/solutions";
import type { EntitySummary, EntityType } from "../lib/types";
import { useAsync, useCanAnalyze, useIsAdmin } from "../lib/hooks";
import { Button, Badge, Card, ErrorBox } from "./ui";
import "./ontology.css";

const actions = {
  calcular_risco: "Calcular risco",
  ativos_proximos: "Ativos próximos",
  impacto_interrupcao: "Impacto de interrupção",
  resumo_indicadores: "Resumo de indicadores",
};
const formats = { string: "Texto", number: "Decimal", integer: "Inteiro", boolean: "Sim / Não" };
type Field = { key: string } & EntityType["properties_schema"][string];
export function TypeDesigner({
  current,
  saved,
  close,
}: {
  current?: EntityType;
  saved: (key: string) => void;
  close: () => void;
}) {
  const [key, setKey] = useState(current?.key || "");
  const [label, setLabel] = useState(current?.label || "");
  const [description, setDescription] = useState(current?.description || "");
  const [color, setColor] = useState(current?.color || "#56ddc5");
  const [fields, setFields] = useState<Field[]>(
    Object.entries(current?.properties_schema || {}).map(([key, spec]) => ({ key, ...spec })),
  );
  const [chosen, setChosen] = useState(current?.actions || []);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const update = (i: number, props: Partial<Field>) =>
    setFields(fields.map((f, j) => (i === j ? { ...f, ...props } : f)));
  const data = {
    key,
    label,
    description,
    color,
    icon: current?.icon || "circle",
    actions: chosen,
    properties_schema: Object.fromEntries(fields.map(({ key, ...f }) => [key, f])),
  };
  async function save() {
    if (fields.some((f) => !f.key) || new Set(fields.map((f) => f.key)).size !== fields.length)
      return setError("Cada campo precisa de uma chave única.");
    setBusy(true);
    setError("");
    try {
      await api.put("/ontology/types/" + encodeURIComponent(key) + (current ? "" : "?create=true"), data);
      saved(key);
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <Card
      title={current ? "Editar tipo" : "Novo tipo de entidade"}
      extra={
        <Button small onClick={close}>
          Fechar
        </Button>
      }
    >
      <div className="design-layout">
        <div className="stack">
          <div className="grid g2">
            <label>
              Nome do tipo
              <input value={label} onChange={(e) => setLabel(e.target.value)} placeholder="Unidade de saúde" />
            </label>
            <label>
              Chave do tipo
              <input
                value={key}
                disabled={!!current}
                onChange={(e) => setKey(e.target.value)}
                placeholder="unidade_saude"
              />
            </label>
          </div>
          <label>
            Descrição do tipo
            <input value={description} onChange={(e) => setDescription(e.target.value)} />
          </label>
          <span className="small muted">
            Use letras minúsculas, números e sublinhado nas chaves. A definição vale para todo o catálogo.
          </span>
          {fields.map((f, i) => (
            <div className="design-field" key={i}>
              <label>
                Chave do campo
                <input value={f.key} onChange={(e) => update(i, { key: e.target.value })} placeholder="leitos" />
              </label>
              <label>
                Rótulo
                <input value={f.label || ""} onChange={(e) => update(i, { label: e.target.value })} />
              </label>
              <label>
                Formato
                <select value={f.type} onChange={(e) => update(i, { type: e.target.value })}>
                  {Object.entries(formats).map(([k, v]) => (
                    <option key={k} value={k}>
                      {v}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Unidade
                <input value={f.unit || ""} onChange={(e) => update(i, { unit: e.target.value })} />
              </label>
              <label className="row gap-sm">
                <input
                  type="checkbox"
                  checked={!!f.required}
                  onChange={(e) => update(i, { required: e.target.checked })}
                />
                Obrigatório
              </label>
              <Button small onClick={() => setFields(fields.filter((_, j) => i !== j))}>
                Remover
              </Button>
            </div>
          ))}
          <div>
            <Button
              disabled={fields.length >= 48}
              onClick={() => setFields([...fields, { key: "", type: "string" }])}
            >
              <Plus size={14} />
              Adicionar campo
            </Button>
          </div>
          <strong>Ações de análise</strong>
          <div className="row wrap gap">
            {Object.entries(actions).map(([k, v]) => (
              <label className="row gap-sm" key={k}>
                <input
                  type="checkbox"
                  checked={chosen.includes(k)}
                  onChange={() => setChosen(chosen.includes(k) ? chosen.filter((a) => a !== k) : [...chosen, k])}
                />
                {v}
              </label>
            ))}
          </div>
          <ErrorBox error={error} />
          <div className="row gap wrap">
            <Button
              variant="primary"
              disabled={!/^[a-z][a-z0-9_]{1,63}$/.test(key) || !label.trim() || busy}
              onClick={save}
            >
              <Save size={14} />
              Salvar tipo
            </Button>
            {current && (
              <Button onClick={() => download(key + ".type.json", JSON.stringify(data, null, 2))}>
                Exportar definição
              </Button>
            )}
          </div>
        </div>
        <div className="design-preview stack" style={{ borderTopColor: color }}>
          <label className="row gap">
            Cor <input type="color" value={color} onChange={(e) => setColor(e.target.value)} />
          </label>
          <h3 style={{ color }}>{label || "Prévia"}</h3>
          <code>{key}</code>
          <span>{description}</span>
          {fields.map((f, i) => (
            <div key={i} className="row spread gap">
              <strong>
                {f.label || f.key}
                {f.required ? " *" : ""}
              </strong>
              <Badge>
                {formats[f.type as keyof typeof formats]} {f.unit}
              </Badge>
            </div>
          ))}
          {chosen.map((a) => (
            <span key={a} className="small muted">
              → {actions[a as keyof typeof actions]}
            </span>
          ))}
        </div>
      </div>
    </Card>
  );
}

type Rule = { key: string; label: string; start: string; end: string };
function Picker({
  label,
  type,
  onChange,
  value,
}: {
  label: string;
  type: string;
  onChange: (id: string) => void;
  value: string;
}) {
  const [q, setQ] = useState("");
  const list = useAsync(() => api.get<{ items: EntitySummary[] }>("/entities", { type, q, limit: 30 }), [type, q]);
  return (
    <div className="stack">
      <label>
        Buscar {label}
        <input
          value={q}
          onChange={(e) => {
            setQ(e.target.value);
            onChange("");
          }}
          placeholder="Nome ou identificador"
        />
      </label>
      <label>
        Entidade de {label}
        <select value={value} onChange={(e) => onChange(e.target.value)}>
          <option value="">Selecione</option>
          {list.data?.items.map((item) => (
            <option key={item.id} value={item.id}>
              {item.name} · {item.id}
            </option>
          ))}
        </select>
      </label>
      <ErrorBox error={list.error} />
    </div>
  );
}
function Connect({ rule }: { rule: Rule }) {
  const [src, setSrc] = useState("");
  const [dst, setDst] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [created, setCreated] = useState("");
  async function save() {
    setBusy(true);
    setError("");
    setCreated("");
    try {
      await api.post("/relations", { kind: rule.key, source_id: src, target_id: dst });
      setCreated(src);
      setDst("");
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="stack">
      <div className="grid g2">
        <Picker type={rule.start} label="origem" value={src} onChange={setSrc} />
        <Picker type={rule.end} label="destino" value={dst} onChange={setDst} />
      </div>
      <ErrorBox error={error} />
      <div className="row gap wrap">
        <Button variant="primary" disabled={busy || !src || !dst || src === dst} onClick={save}>
          Vincular entidades
        </Button>
        {created && <Link to={"/entity/" + encodeURIComponent(created)}>Ver vínculo na entidade</Link>}
      </div>
    </div>
  );
}
export function Relations({
  types,
  kinds,
  selected,
  refresh,
  close,
}: {
  types: EntityType[];
  kinds: Record<string, string>;
  selected: string;
  refresh: () => void;
  close: () => void;
}) {
  const admin = useIsAdmin(),
    can = useCanAnalyze();
  const rules = useAsync(() => api.get<Rule[]>("/ontology/links"));
  const [draft, setDraft] = useState<Rule>({
    start: selected,
    end: types.find((t) => t.key === "uf")?.key || selected,
    key: "",
    label: "",
  });
  const [kind, setKind] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const rule = rules.data?.find((r) => r.key === kind) || { key: kind, label: kinds[kind], start: "", end: "" };
  const pick = (side: "start" | "end") => (
    <label>
      {side === "start" ? "Tipo de origem" : "Tipo de destino"}
      <select value={draft[side]} onChange={(e) => setDraft({ ...draft, [side]: e.target.value })}>
        {types.map((t) => (
          <option key={t.key} value={t.key}>
            {t.label}
          </option>
        ))}
      </select>
    </label>
  );
  const show = (key: string) => {
    const t = types.find((t) => t.key === key);
    return <Badge color={t?.color}>{t?.label || "Qualquer tipo"}</Badge>;
  };
  async function save() {
    setBusy(true);
    setError("");
    try {
      await api.post("/ontology/links", draft);
      await rules.reload();
      refresh();
      setKind(draft.key);
      setDraft({ ...draft, key: "", label: "" });
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <Card
      title="Relações do catálogo"
      extra={
        <Button small onClick={close}>
          Fechar
        </Button>
      }
    >
      <div className="stack">
        {admin && (
          <details>
            <summary>Definir relação entre tipos</summary>
            <div className="grid g2" style={{ margin: "12px 0" }}>
              {pick("start")}
              {pick("end")}
              <label>
                Chave da relação
                <input
                  value={draft.key}
                  onChange={(e) => setDraft({ ...draft, key: e.target.value })}
                  placeholder="atende"
                />
              </label>
              <label>
                Nome da relação
                <input
                  value={draft.label}
                  onChange={(e) => setDraft({ ...draft, label: e.target.value })}
                  placeholder="Atende"
                />
              </label>
            </div>
            <Button disabled={busy || !draft.key || !draft.label} onClick={save}>
              Salvar relação
            </Button>
          </details>
        )}
        <ErrorBox error={error || rules.error} />
        <label>
          Tipo de relação
          <select value={kind} onChange={(e) => setKind(e.target.value)}>
            <option value="">Escolha uma relação</option>
            {Object.entries(kinds).map(([k, v]) => (
              <option key={k} value={k}>
                {v} · {k}
              </option>
            ))}
          </select>
        </label>
        {kind && (
          <>
            <div className="row wrap gap design-preview">
              {show(rule.start)}
              <ArrowRight size={17} />
              {rule.label}
              <ArrowRight size={17} />
              {show(rule.end)}
            </div>
            {can && <Connect rule={rule} key={kind} />}
          </>
        )}
      </div>
    </Card>
  );
}
