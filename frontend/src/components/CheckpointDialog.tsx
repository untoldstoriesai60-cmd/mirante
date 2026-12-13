import { useEffect, useId, useRef, useState } from "react";
import { ShieldAlert } from "lucide-react";
import { api, onCheckpointRequired, type CheckpointRequest } from "../lib/api";

interface Pending {
  req: CheckpointRequest;
  resolve: (ok: boolean) => void;
}

/**
 * Pede finalidade e base legal quando a API exige um checkpoint (HTTP 428) e repete o pedido original.
 * Pedidos simultâneos para a mesma marcação compartilham uma única resposta.
 */
export default function CheckpointDialog() {
  const dialog = useRef<HTMLDialogElement>(null);
  const waiting = useRef(new Map<string, Promise<boolean>>());
  const [pending, setPending] = useState<Pending>();
  const [purpose, setPurpose] = useState("");
  const [basis, setBasis] = useState("");
  const [justification, setJustification] = useState("");
  const [reference, setReference] = useState("");
  const [hours, setHours] = useState(4);
  const [error, setError] = useState<string>();
  const [busy, setBusy] = useState(false);
  const uid = useId();

  useEffect(() => {
    onCheckpointRequired((req) => {
      const open = waiting.current.get(req.checkpoint);
      if (open) return open;
      const promise = new Promise<boolean>((resolve) => setPending({ req, resolve }));
      waiting.current.set(req.checkpoint, promise);
      promise.finally(() => waiting.current.delete(req.checkpoint));
      return promise;
    });
    return () => onCheckpointRequired(undefined);
  }, []);

  useEffect(() => {
    if (!pending) return;
    setPurpose(Object.keys(pending.req.purposes)[0] ?? "");
    setBasis("");
    setError(undefined);
    if (!dialog.current?.open) dialog.current?.showModal();
  }, [pending]);

  const finish = (ok: boolean) => {
    pending?.resolve(ok);
    setPending(undefined);
    setJustification("");
    setReference("");
    dialog.current?.close();
  };

  const submit = async () => {
    if (!pending) return;
    setBusy(true);
    setError(undefined);
    try {
      await api.post("/governanca/checkpoints", {
        marking: pending.req.checkpoint, purpose, legal_basis: basis, justification, reference, hours,
      });
      finish(true);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <dialog ref={dialog} className="checkpoint-dialog" aria-labelledby="checkpoint-title"
      onCancel={(e) => { e.preventDefault(); finish(false); }}>
      {pending && (
        <form method="dialog" onSubmit={(e) => { e.preventDefault(); void submit(); }}>
          <h2 id="checkpoint-title"><ShieldAlert size={18} /> Acesso a dados: {pending.req.label}</h2>
          <p className="muted">{pending.req.message} O registro fica no histórico de acessos e pode ser mostrado ao titular.</p>
          <div className="field">
            <label htmlFor={`${uid}-f`}>Finalidade</label>
            <select id={`${uid}-f`} value={purpose} onChange={(e) => setPurpose(e.target.value)} required>
              {Object.entries(pending.req.purposes).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
          </div>
          <div className="field">
            <label htmlFor={`${uid}-b`}>Base legal</label>
            <select id={`${uid}-b`} value={basis} onChange={(e) => setBasis(e.target.value)} required>
              <option value="" disabled>Escolha a base legal</option>
              {Object.entries(pending.req.legal_bases).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
          </div>
          <div className="field">
            <label htmlFor={`${uid}-j`}>Justificativa</label>
            <textarea id={`${uid}-j`} rows={3} value={justification} onChange={(e) => setJustification(e.target.value)} required minLength={20}
              placeholder="Por que este acesso é necessário para a finalidade escolhida (mínimo de 20 caracteres)" />
          </div>
          <div className="row gap">
            <label style={{ flex: 2 }}>Processo ou referência
              <input value={reference} onChange={(e) => setReference(e.target.value)} placeholder="SEI, ofício, protocolo" />
            </label>
            <label style={{ flex: 1 }}>Validade
              <select value={hours} onChange={(e) => setHours(Number(e.target.value))}>
                {[1, 2, 4, 8, 12].map((h) => <option key={h} value={h}>{h} h</option>)}
              </select>
            </label>
          </div>
          {error && <div className="error-box">{error}</div>}
          <div className="row gap" style={{ justifyContent: "flex-end" }}>
            <button type="button" className="btn" onClick={() => finish(false)}>Cancelar</button>
            <button type="submit" className="btn btn-primary" disabled={busy || !basis || justification.trim().length < 20}>
              Registrar e continuar
            </button>
          </div>
        </form>
      )}
    </dialog>
  );
}
