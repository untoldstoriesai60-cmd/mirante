import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Download, Lock, Unlock } from "lucide-react";
import EntityPicker from "../components/EntityPicker";
import { Badge, Card, ErrorBox, Loading, Page } from "../components/ui";
import { useIsAdmin } from "../lib/hooks";
import { type CheckpointInfo, type RetentionPolicy, errorText, fmtDateTime, governance } from "../lib/platform";

type Catalog = Awaited<ReturnType<typeof governance.markings>>;

export default function Privacy() {
  const isAdmin = useIsAdmin();
  const [cat, setCat] = useState<Catalog>();
  const [error, setError] = useState<string>();
  useEffect(() => { governance.markings().then(setCat).catch((e) => setError(errorText(e))); }, []);
  return (
    <Page title="Privacidade e acesso"
      subtitle="Marcações por classificação (LAI) e controles (dados pessoais, sigilo fiscal, investigação, defesa), habilitações, finalidades registradas, registro de acessos, atendimento ao titular e retenção.">
      <ErrorBox error={error} />
      {!cat ? <Loading /> : (
        <>
          <Card title="Marcações" extra={
            <span className="muted small">
              Você: {cat.me.unrestricted ? "acesso local sem restrição de visibilidade" : `nível ${cat.me.level}`}
              {cat.me.controls.length > 0 && ` · controles ${cat.me.controls.join(", ")}`}
            </span>
          }>
            <div className="table-wrap">
              <table>
                <thead><tr><th>Marcação</th><th>Categoria</th><th>Objetos</th><th>Exige finalidade</th><th>Sua habilitação</th></tr></thead>
                <tbody>
                  {cat.markings.map((m) => (
                    <tr key={m.key} title={m.description}>
                      <td><Badge color={m.color ?? undefined}>{m.label}</Badge> <span className="muted small">{m.key}</span></td>
                      <td>{m.category === "classificacao" ? `Classificação (nível ${m.level})` : "Controle"}</td>
                      <td>{m.objects.toLocaleString("pt-BR")}</td>
                      <td>{m.requires_checkpoint ? "sim" : "não"}</td>
                      <td>{m.granted ? <><Unlock size={13} /> habilitado</> : <><Lock size={13} /> sem acesso</>}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
          <div className="grid g2">
            <Checkpoints isAdmin={isAdmin} />
            {isAdmin && <Grants cat={cat} />}
          </div>
          <div className="grid g2">
            <Subject />
            {isAdmin && <Accesses />}
          </div>
          <Retention isAdmin={isAdmin} markings={cat.markings.map((m) => m.key)} />
        </>
      )}
    </Page>
  );
}

function Checkpoints({ isAdmin }: { isAdmin: boolean }) {
  const [mine, setMine] = useState(true);
  const [items, setItems] = useState<CheckpointInfo[]>();
  const load = useCallback(() => governance.checkpoints(mine).then(setItems).catch(() => setItems([])), [mine]);
  useEffect(() => { load(); }, [load]);
  return (
    <Card title="Finalidades registradas" extra={isAdmin ? (
      <select value={mine ? "mine" : "all"} onChange={(e) => setMine(e.target.value === "mine")} style={{ width: "auto" }} aria-label="De quem">
        <option value="mine">Minhas</option><option value="all">De todos</option>
      </select>
    ) : undefined}>
      <p className="muted small">Abertas automaticamente quando um dado marcado exige finalidade. Valem por poucas horas.</p>
      {!items ? <Loading /> : items.map((c) => (
        <div key={c.id} className={`flag ${c.active ? "" : "baixa"} small`} style={{ marginBottom: 6 }}>
          <div className="row gap" style={{ justifyContent: "space-between" }}>
            <strong>{c.marking} · {c.purpose_label}</strong>
            {c.active && <button className="btn btn-sm" onClick={() => governance.closeCheckpoint(c.id).then(load)}>Encerrar</button>}
          </div>
          <div>{c.legal_basis_label}</div>
          <div className="muted">{c.username} · {fmtDateTime(c.created_at)} até {fmtDateTime(c.expires_at)}{c.reference ? ` · ${c.reference}` : ""}{c.revoked ? " · encerrado" : ""}</div>
          <div>{c.justification}</div>
        </div>
      ))}
      {items && !items.length && <p className="muted">Nenhuma.</p>}
    </Card>
  );
}

function Grants({ cat }: { cat: Catalog }) {
  const [items, setItems] = useState<Awaited<ReturnType<typeof governance.grants>>>();
  const [form, setForm] = useState({ username: "", marking: "", justification: "" });
  const [error, setError] = useState<string>();
  const load = useCallback(() => governance.grants().then(setItems).catch((e) => setError(errorText(e))), []);
  useEffect(() => { load(); }, [load]);
  const grant = async () => {
    setError(undefined);
    try { await governance.grant(form); setForm({ ...form, justification: "" }); load(); } catch (e) { setError(errorText(e)); }
  };
  return (
    <Card title="Habilitações">
      {!items ? <Loading /> : items.map((g) => (
        <div key={`${g.username}${g.marking}`} className="row gap small" style={{ justifyContent: "space-between", borderBottom: "1px solid var(--border)", padding: "4px 0" }}>
          <span><strong>{g.username}</strong> · {g.marking} <span className="muted">por {g.granted_by} em {fmtDateTime(g.granted_at)}</span></span>
          <button className="btn btn-sm" onClick={() => governance.revoke(g.username, g.marking).then(load)}>Revogar</button>
        </div>
      ))}
      <div className="grid" style={{ gap: 8, marginTop: 10 }}>
        <div className="row gap">
          <label style={{ flex: 1 }}>Usuário<input value={form.username} onChange={(e) => setForm({ ...form, username: e.target.value })} /></label>
          <label style={{ flex: 1 }}>Marcação
            <select value={form.marking} onChange={(e) => setForm({ ...form, marking: e.target.value })}>
              <option value="" disabled>Escolha</option>{cat.markings.map((m) => <option key={m.key} value={m.key}>{m.label}</option>)}
            </select>
          </label>
        </div>
        <label>Justificativa<input value={form.justification} onChange={(e) => setForm({ ...form, justification: e.target.value })} placeholder="Ato, portaria ou função que justifica (mínimo de 10 caracteres)" /></label>
        <button className="btn btn-primary" onClick={grant} disabled={!form.username || !form.marking || form.justification.trim().length < 10}>Conceder</button>
        <ErrorBox error={error} />
      </div>
    </Card>
  );
}

function Subject() {
  const [id, setId] = useState("");
  const [report, setReport] = useState<Record<string, unknown>>();
  const [error, setError] = useState<string>();
  const load = async (eid: string) => {
    setId(eid); setError(undefined); setReport(undefined);
    try { setReport(await governance.subject(eid)); } catch (e) { setError(errorText(e)); }
  };
  const download = () => {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([JSON.stringify(report, null, 2)], { type: "application/json" }));
    a.download = `relatorio-titular-${id.replace(/[^a-z0-9]+/gi, "-")}.json`;
    a.click();
    URL.revokeObjectURL(a.href);
  };
  const accesses = (report?.acessos as { em?: string; acao?: string; finalidade?: string; base_legal?: string }[] | undefined) ?? [];
  const titular = report?.titular as { nome?: string; origem?: string } | undefined;
  return (
    <Card title="Atendimento ao titular (LGPD, arts. 18 e 19)">
      <EntityPicker label="Pessoa" type="pessoa" onPick={(eid) => load(eid)} />
      <ErrorBox error={error} />
      {report && (
        <div className="grid" style={{ gap: 6, marginTop: 10 }}>
          <strong>{titular?.nome}</strong>
          <span className="small muted">Origem: {titular?.origem ?? "—"} · {(report.identificadores as unknown[]).length} identificador(es) · {(report.vinculos as unknown[]).length} vínculo(s) · {accesses.length} acesso(s) registrado(s)</span>
          {accesses.slice(0, 8).map((a, i) => (
            <span key={i} className="small">{fmtDateTime(a.em)} · {a.acao}{a.finalidade ? ` · ${a.finalidade}` : ""}</span>
          ))}
          <div className="row gap">
            <button className="btn btn-sm" onClick={download}><Download size={14} /> Baixar relatório</button>
            <Link className="btn btn-sm" to={`/atlas/investigacao?id=${encodeURIComponent(id)}`}>Abrir dossiê</Link>
          </div>
        </div>
      )}
    </Card>
  );
}

function Accesses() {
  const [items, setItems] = useState<Awaited<ReturnType<typeof governance.accesses>>>();
  const [user, setUser] = useState("");
  useEffect(() => {
    const id = setTimeout(() => governance.accesses(user ? { username: user } : {}).then(setItems).catch(() => setItems([])), 250);
    return () => clearTimeout(id);
  }, [user]);
  return (
    <Card title="Registro de acessos a dados pessoais" extra={<input value={user} onChange={(e) => setUser(e.target.value)} placeholder="Filtrar por usuário" style={{ width: 180 }} aria-label="Filtrar por usuário" />}>
      {!items ? <Loading /> : (
        <div className="table-wrap" style={{ maxHeight: 360 }}>
          <table>
            <thead><tr><th>Quando</th><th>Quem</th><th>Objeto</th><th>Ação</th><th>Finalidade</th></tr></thead>
            <tbody>
              {items.map((a) => (
                <tr key={a.id} title={a.justification ?? ""}>
                  <td>{fmtDateTime(a.at)}</td><td>{a.username}</td>
                  <td><Link to={`/atlas/investigacao?id=${encodeURIComponent(a.entity_id)}`}>{a.entity_id}</Link></td>
                  <td>{a.action}</td><td>{a.purpose ?? "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {items && !items.length && <p className="muted">Nenhum acesso registrado.</p>}
    </Card>
  );
}

const TARGET: Record<RetentionPolicy["target"], string> = {
  entidade: "Objetos da ontologia", acesso: "Registros de acesso", trilha: "Pontos de trilha (posições)",
};

function Retention({ isAdmin, markings }: { isAdmin: boolean; markings: string[] }) {
  const [items, setItems] = useState<RetentionPolicy[]>();
  const [error, setError] = useState<string>();
  const [info, setInfo] = useState<string>();
  const [form, setForm] = useState({ name: "", target: "entidade" as RetentionPolicy["target"], type_key: "", marking: "DADOS_PESSOAIS", days: 1825, action: "anonimizar" as RetentionPolicy["action"] });
  const load = useCallback(() => governance.policies().then(setItems).catch((e) => setError(errorText(e))), []);
  useEffect(() => { load(); }, [load]);
  const create = async () => {
    setError(undefined);
    try {
      await governance.createPolicy({ ...form, type_key: form.type_key || null, marking: form.marking || null,
        action: form.target === "entidade" ? form.action : "excluir" });
      load();
    } catch (e) { setError(errorText(e)); }
  };
  const apply = async (p: RetentionPolicy) => {
    if (!confirm(`Aplicar "${p.name}" agora? Registros com mais de ${p.days} dias serão ${p.action === "excluir" ? "excluídos" : "anonimizados"}.`)) return;
    try { const r = await governance.applyPolicy(p.id); setInfo(`${p.name}: ${JSON.stringify(r)}`); load(); } catch (e) { setError(errorText(e)); }
  };
  return (
    <Card title="Retenção">
      <ErrorBox error={error} />
      {info && <p className="small">{info}</p>}
      {!items ? <Loading /> : (
        <div className="table-wrap">
          <table>
            <thead><tr><th>Política</th><th>Alvo</th><th>Prazo</th><th>Ação</th><th>Última aplicação</th><th /></tr></thead>
            <tbody>
              {items.map((p) => (
                <tr key={p.id}>
                  <td>{p.name}</td>
                  <td>{TARGET[p.target]}{p.type_key ? ` · ${p.type_key}` : ""}{p.marking ? ` · ${p.marking}` : ""}</td>
                  <td>{p.days} dias</td><td>{p.action}</td>
                  <td>{fmtDateTime(p.last_run_at)} <span className="muted small">{p.last_result ? JSON.stringify(p.last_result) : ""}</span></td>
                  <td>{isAdmin && <button className="btn btn-sm" onClick={() => apply(p)}>Aplicar</button>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {isAdmin && (
        <div className="row gap wrap" style={{ alignItems: "flex-end", marginTop: 10 }}>
          <label>Nome<input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} placeholder="Sócios após 5 anos" /></label>
          <label>Alvo<select value={form.target} onChange={(e) => setForm({ ...form, target: e.target.value as RetentionPolicy["target"] })}>
            {Object.entries(TARGET).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
          {form.target === "entidade" && <>
            <label>Tipo<input value={form.type_key} onChange={(e) => setForm({ ...form, type_key: e.target.value })} placeholder="pessoa" style={{ width: 120 }} /></label>
            <label>Marcação<select value={form.marking} onChange={(e) => setForm({ ...form, marking: e.target.value })}>
              <option value="">Escolha</option>{markings.map((m) => <option key={m}>{m}</option>)}</select></label>
            <label>Ação<select value={form.action} onChange={(e) => setForm({ ...form, action: e.target.value as RetentionPolicy["action"] })}>
              <option value="anonimizar">Anonimizar</option><option value="excluir">Excluir</option></select></label>
          </>}
          <label>Dias<input type="number" min={1} value={form.days} onChange={(e) => setForm({ ...form, days: Number(e.target.value) })} style={{ width: 100 }} /></label>
          <button className="btn btn-primary" onClick={create} disabled={form.name.trim().length < 3}>Criar política</button>
        </div>
      )}
    </Card>
  );
}
