import { useState, type ReactNode } from "react";
import { ChevronDown, ChevronUp } from "lucide-react";

export default function LayerPanel({ title, actions, children }: {
  title: string; actions?: ReactNode; children: ReactNode;
}) {
  const [open, setOpen] = useState(() => window.innerWidth > 1000);
  return (
    <div className="map-panel" style={{ width: open ? 280 : "fit-content" }}>
      <div className="row spread gap">
        <button className="btn btn-ghost btn-sm" aria-expanded={open} onClick={() => setOpen(!open)}>
          {open ? <ChevronUp size={15} /> : <ChevronDown size={15} />} {title}
        </button>
        {actions}
      </div>
      {open && children}
    </div>
  );
}
