import { Link } from "react-router-dom";
import { ExternalLink } from "lucide-react";
import { api } from "../lib/api";
import type { Origin } from "../lib/cases";
import { fmt, fmtDateTime } from "../lib/format";
import { useAsync } from "../lib/hooks";
import { ErrorBox, Loading } from "./ui";

export function Source({ origin }: { origin: Origin }) {
  return (
    <div className="source small">
      <a href={origin.url} target="_blank" rel="noreferrer">
        {origin.source} · {origin.original_id} <ExternalLink size={12} />
      </a>
      <Link to={`/data?run=${origin.run_id}`}>Coleta #{origin.run_id} · {fmtDateTime(origin.collected_at)}</Link>
      {origin.fact_date && <span>Referência · {origin.fact_date}</span>}
    </div>
  );
}

interface Version extends Origin {
  snapshot: { value?: number };
  previous_value: number | null;
}

export function Versions({ kind, recordKey }: { kind: "entity" | "observation" | "event"; recordKey: string }) {
  const versions = useAsync(() => api.get<Version[]>("/provenance", { kind, key: recordKey }), [kind, recordKey]);
  if (versions.error) return <ErrorBox error={versions.error} />;
  if (versions.loading) return <Loading />;
  if (!versions.data?.length) return <span className="muted small">Sem coleta vinculada a este registro.</span>;
  return (
    <div className="stack source-list">
      {versions.data.map((v) => (
        <details key={v.id}>
          <summary>Coleta #{v.run_id} · {fmtDateTime(v.collected_at)}
            {v.snapshot.value != null && <> · {v.previous_value != null && <>{fmt(v.previous_value)} → </>}{fmt(v.snapshot.value)}</>}
          </summary>
          <Source origin={v} />
          <pre className="code">{JSON.stringify(v.snapshot, null, 2)}</pre>
        </details>
      ))}
    </div>
  );
}
