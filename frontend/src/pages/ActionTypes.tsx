import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { CheckCircle2, Send } from "lucide-react";
import EntityPicker from "../components/EntityPicker";
import { Badge, Card, ErrorBox, Loading, Page } from "../components/ui";
import { useCanAnalyze, useIsAdmin } from "../lib/hooks";
import { type ActionLogItem, type ActionParam, type ActionType, actions, errorText, fmtDateTime } from "../lib/platform";

const OP_LABEL: Record<string, string> = {
  create_object: "cria objeto", modify_object: "altera objeto", delete_object: "apaga objeto", create_link: "cria vínculo",
  delete_link: "remove vínculo", add_markings: "aplica marcação", function: "executa função",
};

const TEMPLATE = JSON.stringify({
  key: "nova_acao", label: "Nova ação", description: "O que a ação faz", target_type: null,
  parameters: [{ key: "objeto", label: "Objeto", type: "object", required: true }],
  criteria: [{ kind: "role", role: "analyst", message: "Somente analistas." }],
  rules: [{ op: "modify_object", target: "{objeto}", properties: { revisado_por: "{user}" } }],
  requires_justification: true,
}, null, 2);

function Field({ p, value, onChange }: { p: ActionParam; value: unknown; onChange: (v: unknown) => void }) {
  const label = `${p.label ?? p.key}${p.required ? " *" : ""}`;
  if (p.type === "object") {
    return (
      <div>
        <EntityPicker label={label} type={p.object_type} onPick={(id) => onChange(id)} />
        {value ? <span className="muted small">Selecionado: {String(value)}</span> : null}
      </div>
    );
  }
  if (p.type === "boolean") {
    return <label className="inline"><input type="checkbox" checked={!!value} onChange={(e) => onChange(e.target.checked)} /> {label}</label>;
  }
  if (p.type === "enum") {
    return (
      <label>{label}
        <select value={String(value ?? "")} onChange={(e) => onChange(e.target.value)}>
          <option value="" />{p.options?.map((o) => <option key={o}>{o}</option>)}
        </select>
      </label>
    );
  }
  const type = p.type === "date" ? "date" : p.type === "number" || p.type === "integer" ? "number" : "text";
  return (
    <label>{label}
      <input type={type} step={p.type === "integer" ? 1 : "any"} value={String(value ?? "")}
        onChange={(e) => onChange(type === "number" ? (e.target.value === "" ? "" : Number(e.target.value)) : e.target.value)} />
    </label>
  );
}

export default function ActionTypes() {
  const canAnalyze = useCanAnalyze();
  const isAdmin = useIsAdmin();
  const [items, setItems] = useState<ActionType[]>();
  const [key, setKey] = useState("");
  const [values, setValues] = useState<Record<string, unknown>>({});
  const [justification, setJustification] = useState("");
  const [check, setCheck] = useState<{ ok: boolean; falhas: string[] }>();
  const [result, setResult] = useState<string>();
  const [log, setLog] = useState<ActionLogItem[]>([]);
  const [error, setError] = useState<string>();
  const [editor, setEditor] = useState<string>();

  const load = useCallback(() => actions.list().then((l) => { setItems(l); setKey((k) => k || l[0]?.key || ""); }).catch((e) => setError(errorText(e))), []);
  const loadLog = useCallback(() => { if (canAnalyze) actions.log(key || undefined).then(setLog).catch(() => undefined); }, [key, canAnalyze]);
  useEffect(() => { load(); }, [load]);
  useEffect(() => { loadLog(); setValues({}); setCheck(undefined); setResult(undefined); }, [loadLog]);

  const a = items?.find((x) => x.key === key);
  const params = () => Object.fromEntries(Object.entries(values).filter(([, v]) => v !== "" && v !== undefined));
  const validate = async () => {
    setError(undefined);
    try { setCheck(await actions.validate(key, params())); } catch (e) { setError(errorText(e)); }
  };
  const submit = async () => {
    setError(undefined); setResult(undefined);
    try {
      const r = await actions.submit(key, params(), justification);
      setResult(`Registro #${r.log_id}: ${r.edited.length} objeto(s) alterado(s).`);
      setValues({}); setJustification(""); setCheck(undefined); loadLog();
    } catch (e) { setError(errorText(e)); }
  };
  const saveDefinition = async () => {
    setError(undefined);
    try {
      const saved = await actions.save(JSON.parse(editor ?? "{}"));
      setEditor(undefined); await load(); setKey(saved.key);
    } catch (e) { setError(errorText(e)); }
  };

  return (
    <Page title="Tipos de ação"
      subtitle="Mudanças na ontologia feitas por formulários com regras, critérios de envio e registro. Cada envio grava quem fez, com quais parâmetros e sob qual versão da ação."
      actions={isAdmin ? <button className="btn" onClick={() => setEditor(a ? JSON.stringify({ ...a, version: undefined, created_by: undefined, updated_at: undefined }, null, 2) : TEMPLATE)}>Editar definição</button> : undefined}>
      <ErrorBox error={error} />
      {!items ? <Loading /> : (
        <div className="grid g-main">
          <div className="grid">
            <div className="tabs" role="tablist">
              {items.map((x) => (
                <button key={x.key} role="tab" aria-selected={key === x.key} className={`tab ${key === x.key ? "active" : ""}`} onClick={() => setKey(x.key)}>{x.label}</button>
              ))}
              {isAdmin && <button className="tab" onClick={() => setEditor(TEMPLATE)}>+ Nova</button>}
            </div>
            {editor !== undefined && (
              <Card title="Definição da ação (JSON)">
                <textarea className="mono" rows={18} value={editor} onChange={(e) => setEditor(e.target.value)} aria-label="Definição da ação" />
                <p className="muted small">Operações: {Object.keys(OP_LABEL).join(", ")}. Valores entre chaves usam parâmetros e {"{user}"}, {"{today}"}, {"{uuid}"}.</p>
                <div className="row gap">
                  <button className="btn btn-primary" onClick={saveDefinition}>Salvar nova versão</button>
                  <button className="btn" onClick={() => setEditor(undefined)}>Cancelar</button>
                </div>
              </Card>
            )}
            {a && (
              <Card title={<>{a.label} <span className="muted small">· versão {a.version}</span></>}>
                <p className="muted">{a.description}</p>
                <p className="small">
                  Efeitos: {a.rules.map((r) => OP_LABEL[String(r.op)] ?? String(r.op)).join(", ")}
                  {a.writeback && <> · envia ao sistema de origem</>}
                </p>
                {canAnalyze ? (
                  <div className="grid" style={{ gap: 10 }}>
                    {a.parameters.map((p) => (
                      <Field key={p.key} p={p} value={values[p.key]} onChange={(v) => setValues((x) => ({ ...x, [p.key]: v }))} />
                    ))}
                    {a.requires_justification && (
                      <label>Justificativa *<textarea rows={2} value={justification} onChange={(e) => setJustification(e.target.value)} /></label>
                    )}
                    <div className="row gap">
                      <button className="btn" onClick={validate}><CheckCircle2 size={15} /> Verificar critérios</button>
                      <button className="btn btn-primary" onClick={submit}><Send size={15} /> Enviar</button>
                    </div>
                    {check && (check.ok ? <span className="small" style={{ color: "var(--ok)" }}>Critérios atendidos.</span>
                      : check.falhas.map((f, i) => <span key={i} className="small" style={{ color: "var(--danger)" }}>{f}</span>))}
                    {result && <span className="small">{result}</span>}
                  </div>
                ) : <p className="muted">Ações exigem o papel de analista.</p>}
              </Card>
            )}
          </div>
          <Card title="Registro de envios">
            {log.map((l) => (
              <div key={l.id} className="small" style={{ borderBottom: "1px solid var(--border)", padding: "6px 0" }}>
                <strong>#{l.id}</strong> {items.find((x) => x.key === l.action)?.label ?? l.action} <Badge>v{l.version}</Badge>
                <div className="muted">{fmtDateTime(l.at)} · {l.user}</div>
                {l.justification && <div>{l.justification}</div>}
                <div>{l.edited.map((id) => <Link key={id} to={`/atlas/investigacao?id=${encodeURIComponent(id)}`} style={{ marginRight: 8 }}>{id}</Link>)}</div>
              </div>
            ))}
            {!log.length && <p className="muted">Nenhum envio registrado.</p>}
          </Card>
        </div>
      )}
    </Page>
  );
}
