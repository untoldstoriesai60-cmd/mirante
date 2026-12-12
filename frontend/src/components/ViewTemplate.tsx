import { useState } from "react";
import { api } from "../lib/api";
import { download } from "../lib/solutions";
import type { View, ViewKind } from "../lib/operations";
import { Button, ErrorBox } from "./ui";

type Template = { kind: ViewKind; items: unknown[]; name: string };
interface Options<T> {
  root: string;
  view?: View<T>;
  kind: ViewKind;
  saved: (view: View<T>) => Promise<void>;
}

export default function ViewTemplate<T>({ root, kind, view, saved }: Options<T>) {
  const [draft, setDraft] = useState<Template>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  async function read(file: File) {
    setDraft(undefined);
    setError("");
    setBusy(true);
    try {
      if (file.size > 128000) throw Error("Arquivo maior que 128 KB.");
      const data = JSON.parse(await file.text());
      if (
        data?.kind !== kind ||
        typeof data.name !== "string" ||
        !Array.isArray(data.items) ||
        Object.keys(data).some((k) => !["kind", "name", "items"].includes(k))
      )
        throw Error("Use um modelo JSON deste editor que contenha apenas kind, name e items.");
      setDraft(data);
    } catch (e) {
      setError(e instanceof SyntaxError ? "Arquivo JSON inválido." : String(e));
    } finally {
      setBusy(false);
    }
  }
  async function install() {
    if (!draft) return;
    setBusy(true);
    setError("");
    try {
      const result = await api.post<View<T>>(root + "/views", draft);
      setDraft(undefined);
      await saved(result);
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <details>
      <summary style={{ cursor: "pointer" }} className="small">
        Modelos da biblioteca
      </summary>
      <div className="stack" style={{ marginTop: 12 }}>
        <p className="small muted">
          O modelo contém nome, textos, referências e parâmetros dos blocos. Revise esses campos antes de
          compartilhar. A importação cria uma cópia{" "}
          {kind === "pipeline" ? "compartilhada no projeto, sem executar a automação" : "privada"}. Salve suas
          alterações antes de abrir uma cópia.
        </p>
        <div className="row gap wrap">
          {view && (
            <Button
              small
              onClick={() =>
                download(kind + ".json", JSON.stringify({ kind, name: view.name, items: view.items }, null, 2))
              }
            >
              Exportar modelo salvo
            </Button>
          )}
          <label>
            Importar modelo salvo
            <input
              type="file"
              disabled={busy}
              accept=".json"
              onChange={(e) => {
                const f = e.target.files?.[0];
                e.target.value = "";
                if (f) read(f);
              }}
            />
          </label>
          <a
            href="https://github.com/untoldstoriesai60-cmd/mirante/tree/main/biblioteca"
            target="_blank"
            rel="noreferrer"
          >
            Ver exemplos no GitHub
          </a>
        </div>
        <ErrorBox error={error} />
        {draft && (
          <>
            <label>
              Nome da cópia
              <input
                value={draft.name}
                maxLength={100}
                disabled={busy}
                onChange={(e) => setDraft({ ...draft, name: e.target.value })}
              />
            </label>
            <label>
              Blocos para revisão
              <textarea rows={7} readOnly value={JSON.stringify(draft.items, null, 2)} className="mono" />
            </label>
            <div className="row gap">
              <Button variant="primary" small onClick={install} disabled={busy || !draft.name.trim()}>
                Validar e criar cópia
              </Button>
              <Button small onClick={() => setDraft(undefined)} disabled={busy}>
                Descartar arquivo
              </Button>
            </div>
          </>
        )}
      </div>
    </details>
  );
}
