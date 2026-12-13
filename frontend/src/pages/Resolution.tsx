import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { GitMerge, Undo2 } from "lucide-react";
import { Badge, Card, ErrorBox, Loading, Page } from "../components/ui";
import { useCanAnalyze } from "../lib/hooks";
import { type Candidate, errorText, fmtDateTime, investigation } from "../lib/platform";

const STATUS: Record<string, string> = {
  pending: "Pendentes", accepted: "Aceitos", rejected: "Recusados", undone: "Desfeitos",
};

function show(v: unknown): string {
  if (v == null || v === "") return "—";
  if (typeof v === "object") return JSON.stringify(v);
  return String(v);
}

function CandidateCard({ c, onChanged, canAct }: { c: Candidate; onChanged: () => void; canAct: boolean }) {
  const [note, setNote] = useState("");
  const [canonical, setCanonical] = useState(c.left.id);
  const [error, setError] = useState<string>();
  const keys = [...new Set([...Object.keys(c.left.properties), ...Object.keys(c.right.properties)])].sort();
  const act = async (fn: () => Promise<unknown>) => {
    setError(undefined);
    try { await fn(); onChanged(); } catch (e) { setError(errorText(e)); }
  };
  const side = (s: Candidate["left"]) => (
    <div>
      <label className="inline" style={{ fontWeight: 600 }}>
        {(c.status === "pending" || c.status === "undone") && canAct && (
          <input type="radio" name={`canon-${c.id}`} checked={canonical === s.id} onChange={() => setCanonical(s.id)}
            title="Registro canônico (o grupo herda o identificador dele)" />
        )}
        <Link to={`/atlas/investigacao?id=${encodeURIComponent(s.id)}`}>{s.redacted ? "[protegido]" : s.name}</Link>
      </label>
      <div className="muted small">{s.id} · {s.source ?? "sem fonte"}</div>
      {s.markings.length > 0 && <div className="row gap-sm">{s.markings.map((m) => <Badge key={m}>{m}</Badge>)}</div>}
    </div>
  );
  return (
    <Card title={<><GitMerge size={15} /> Semelhança {(c.score * 100).toFixed(0)}% <span className="muted small">· {c.method}</span></>}
      extra={<Badge>{STATUS[c.status] ?? c.status}</Badge>}>
      <div className="compare">
        <span className="head" />{side(c.left)}{side(c.right)}
        {keys.map((k) => {
          const a = show(c.left.properties[k]), b = show(c.right.properties[k]);
          const diff = a !== b;
          return (
            <div key={k} style={{ display: "contents" }}>
              <span className="muted">{k.replace(/_/g, " ")}</span>
              <span className={diff ? "diff" : ""}>{a}</span>
              <span className={diff ? "diff" : ""}>{b}</span>
            </div>
          );
        })}
      </div>
      {Object.keys(c.features).length > 0 && (
        <p className="small muted">Evidências: {Object.entries(c.features).map(([k, v]) => `${k.replace(/_/g, " ")} ${show(v)}`).join(" · ")}</p>
      )}
      {c.history.map((h, i) => (
        <div key={i} className="small muted">{fmtDateTime(h.em)} · {h.por} · {h.acao}{h.nota ? `: ${h.nota}` : ""}</div>
      ))}
      {canAct && (
        <div className="grid" style={{ gap: 8, marginTop: 10 }}>
          <input value={note} onChange={(e) => setNote(e.target.value)} placeholder="Motivo da decisão (obrigatório, fica no histórico)"
            aria-label={`Motivo da decisão ${c.id}`} />
          <div className="row gap">
            {(c.status === "pending" || c.status === "undone") ? (
              <>
                <button className="btn btn-primary btn-sm" disabled={!note.trim()}
                  onClick={() => act(() => investigation.decide(c.id, { accept: true, note, version: c.version, canonical }))}>
                  É o mesmo objeto
                </button>
                <button className="btn btn-sm" disabled={!note.trim()}
                  onClick={() => act(() => investigation.decide(c.id, { accept: false, note, version: c.version }))}>
                  São diferentes
                </button>
              </>
            ) : (
              <button className="btn btn-sm" disabled={!note.trim()}
                onClick={() => act(() => investigation.undo(c.id, { note, version: c.version }))}>
                <Undo2 size={14} /> Desfazer decisão
              </button>
            )}
          </div>
        </div>
      )}
      <ErrorBox error={error} />
    </Card>
  );
}

export default function Resolution() {
  const canAct = useCanAnalyze();
  const [status, setStatus] = useState("pending");
  const [type, setType] = useState("");
  const [types, setTypes] = useState<{ key: string; label: string }[]>([]);
  const [items, setItems] = useState<Candidate[]>();
  const [error, setError] = useState<string>();
  const [scanType, setScanType] = useState("empresa");
  const [threshold, setThreshold] = useState(0.9);
  const [scanResult, setScanResult] = useState<Record<string, number>>();
  const [busy, setBusy] = useState(false);

  const load = useCallback(() => {
    investigation.candidates(status, type || undefined).then(setItems).catch((e) => setError(errorText(e)));
  }, [status, type]);

  useEffect(() => { load(); }, [load]);
  useEffect(() => { investigation.types().then(setTypes).catch(() => undefined); }, []);

  const scan = async () => {
    setBusy(true); setError(undefined);
    try { setScanResult(await investigation.scan(scanType, threshold)); load(); } catch (e) { setError(errorText(e)); } finally { setBusy(false); }
  };

  return (
    <Page title="Resolução de entidades"
      subtitle="Registros de fontes diferentes que parecem ser o mesmo objeto. Identificadores fortes (CNPJ, código IBGE, ICAO, MMSI) unem automaticamente; o resto passa por esta fila com decisão humana registrada e reversível.">
      {canAct && (
        <Card title="Procurar duplicatas">
          <div className="row gap wrap" style={{ alignItems: "flex-end" }}>
            <label>Tipo
              <select value={scanType} onChange={(e) => setScanType(e.target.value)}>
                {types.map((t) => <option key={t.key} value={t.key}>{t.label}</option>)}
              </select>
            </label>
            <label>Semelhança mínima
              <select value={threshold} onChange={(e) => setThreshold(Number(e.target.value))}>
                {[0.98, 0.95, 0.9, 0.85, 0.8].map((v) => <option key={v} value={v}>{Math.round(v * 100)}%</option>)}
              </select>
            </label>
            <button className="btn btn-primary" onClick={scan} disabled={busy}>{busy ? "Comparando…" : "Comparar registros"}</button>
            {scanResult && (
              <span className="muted small">
                {Object.entries(scanResult).filter(([, v]) => typeof v === "number").map(([k, v]) => `${k.replace(/_/g, " ")}: ${v}`).join(" · ")}
              </span>
            )}
          </div>
        </Card>
      )}
      <div className="row gap wrap">
        <div className="tabs" role="tablist">
          {Object.entries(STATUS).map(([k, v]) => (
            <button key={k} role="tab" aria-selected={status === k} className={`tab ${status === k ? "active" : ""}`} onClick={() => setStatus(k)}>{v}</button>
          ))}
        </div>
        <select value={type} onChange={(e) => setType(e.target.value)} aria-label="Filtrar por tipo" style={{ width: "auto" }}>
          <option value="">Todos os tipos</option>
          {types.map((t) => <option key={t.key} value={t.key}>{t.label}</option>)}
        </select>
      </div>
      <ErrorBox error={error} />
      {!items ? <Loading /> : items.length ? (
        <div className="grid g2">
          {items.map((c) => <CandidateCard key={`${c.id}-${c.version}`} c={c} onChanged={load} canAct={canAct} />)}
        </div>
      ) : <p className="muted">Nenhum candidato nesta situação.</p>}
    </Page>
  );
}
