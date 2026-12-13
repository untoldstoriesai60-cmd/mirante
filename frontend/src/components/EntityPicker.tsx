import { useEffect, useState } from "react";
import { investigation } from "../lib/platform";

/** Campo de busca de objetos da ontologia por nome ou identificador. */
export default function EntityPicker({ label, onPick, type, placeholder }: {
  label: string; onPick: (id: string, name: string) => void; type?: string; placeholder?: string;
}) {
  const [q, setQ] = useState("");
  const [items, setItems] = useState<{ id: string; name: string; type: string }[]>([]);
  const [open, setOpen] = useState(false);
  useEffect(() => {
    const s = q.trim();
    if (s.length < 2) { setItems([]); return; }
    const id = setTimeout(() => {
      investigation.searchEntities(s, type).then((r) => { setItems(r.items); setOpen(true); }).catch(() => setItems([]));
    }, 250);
    return () => clearTimeout(id);
  }, [q, type]);
  return (
    <div className="entity-picker">
      <label>{label}
        <input value={q} onChange={(e) => setQ(e.target.value)} onFocus={() => setOpen(true)} placeholder={placeholder ?? "Nome, CNPJ ou código"}
          onKeyDown={(e) => { if (e.key === "Enter" && items[0]) { onPick(items[0].id, items[0].name); setOpen(false); } }} />
      </label>
      {open && items.length > 0 && (
        <div className="entity-picker-list" role="listbox">
          {items.map((it) => (
            <button key={it.id} type="button" role="option" aria-selected={false}
              onClick={() => { onPick(it.id, it.name); setOpen(false); setQ(it.name); }}>
              <span>{it.name}</span><span className="muted small">{it.type} · {it.id}</span>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
