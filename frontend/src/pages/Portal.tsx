import { Link } from "react-router-dom";
import { Boxes, MapPinned, ArrowUpRight, Clock3, FileInput, MessagesSquare, ShieldCheck } from "lucide-react";
import { api } from "../lib/api";
import { useAsync, useCanAnalyze } from "../lib/hooks";
import { fmtInt } from "../lib/format";
import { products, type Product, type Overview } from "../lib/products";
import { ErrorBox } from "../components/ui";

function Brazil() {
  const states = useAsync(async () => {
    const geo: GeoJSON.FeatureCollection<GeoJSON.Polygon | GeoJSON.MultiPolygon> =
      await (await fetch("/br-ufs.geojson")).json();
    return geo.features.map(({ geometry }) => {
      const rings = geometry.type === "Polygon" ? geometry.coordinates : geometry.coordinates.flat();
      return rings.map((ring) => "M" + ring.map(([x, y]) =>
        `${(88 + (x + 54) * 3.65).toFixed(1)},${(88 - (y + 14) * 3.65).toFixed(1)}`).join("L") + "Z").join("");
    });
  });
  return <>
    {[40, 72].map((r) => <circle key={r} cx="88" cy="88" r={r} opacity=".22" strokeDasharray="2 3" />)}
    {states.data?.map((d, i) => <path key={i} d={d} fill="currentColor" fillOpacity=".1" strokeWidth=".85" />)}
    {[[110, 94], [110, 42], [63, 49], [122, 123], [147, 83]].map(([x, y]) =>
      <g key={y}><circle cx={x} cy={y} r="6" opacity=".65" /><circle cx={x} cy={y} r="2" fill="currentColor" /></g>)}
  </>;
}

const range = (count: number) => Array.from({ length: count }, (_, i) => i);

function Artwork({ id }: { id: Product["id"] }) {
  return <svg aria-hidden="true" className="product-art" viewBox="0 0 176 176" stroke="currentColor" fill="none" strokeLinejoin="round">
    {id === "atlas" && <Brazil />}
    {id === "nucleo" && <>
      {range(5).map((i) => <g key={i} opacity={0.32 + i * .17} transform={`translate(88 ${118 - i * 17})`}>
        <path d="M-69 0 0 -34 69 0 0 34Z" fill="#0a2322" fillOpacity=".89" />
        {range(9).map((j) => <path key={j} d={`M${-69 + j * 8.625} ${-j * 4.25}l69 34 M${69 - j * 8.625} ${-j * 4.25}l-69 34`} opacity=".46" strokeWidth=".65" />)}
      </g>)}
      {[19, 88, 157].map((x) => <path key={x} d={`M${x} ${x === 88 ? 84 : 50}v68`} opacity=".6" strokeDasharray="2 3" />)}
    </>}
    {id === "defesa" && <>
      <path d="M9 94l79-40 79 40-79 40z M9 100l79 40 79-40 M9 107l79 40 79-40" opacity=".38" />
      {[[88,93],[53,110],[123,110],[88,128],[88,78]].map(([x,y]) =>
        <g key={x + "-" + y} transform={`translate(${x} ${y})`} strokeWidth="1.05">
          <path d="M0 0l-31-16v-32l31-16 31 16v32Z" fill="#1c3038" />
          <path d="M-31-48 0-32l31-16M0-32V0M-19-54l31 16v10l7-4v-10l-31-16z" />
          <path d="M-25-30l18 9M-25-25l10 5" opacity=".75"/>
        </g>)}
    </>}
    {id === "ia" && range(34).map((i) => <ellipse key={i} cx="88" cy="88" rx="33" ry="72"
      transform={`rotate(${i * 5.294} 88 88)`} strokeWidth=".8" opacity={.4 + .5 * Math.cos(i / 11) ** 2} />)}
    {id === "infra" && range(22).map((i) => {
      const y = 60 + i * 3.4;
      const d = range(71).map((j) => {
        const x = j * 2;
        const height = 54 * Math.exp(-((x - 45 - i) ** 2) / 275) + 23 * Math.exp(-((x - 98) ** 2) / 230);
        return `${x + 28 - i},${(y - height + 8 * Math.sin(x / 20 + i / 9)).toFixed(1)}`;
      });
      return <polyline key={i} points={d.join(" ")} strokeWidth="1.15" opacity={.35 + .03 * i} />;
    })}
  </svg>;
}

export default function Portal() {
  const stats = useAsync(() => api.get<Overview>("/platform/overview"), [], 60000);
  const analyst = useCanAnalyze();
  return <div className="portal">
    <header><h1>Áreas de trabalho</h1><p>Escolha um produto do Mirante para começar.</p></header>
    <nav className="product-grid" aria-label="Produtos">
      {products.map((p) => <Link to={p.items[0].path} key={p.id} className="product-card" data-product={p.id} aria-label={`Abrir ${p.name}`}>
        <div className="product-copy">
          <span className="product-label"><p.icon size={16} />{p.category}</span>
          <h2>{p.name}</h2><p>{p.description}</p>
        </div>
        <Artwork id={p.id} />
        <ArrowUpRight size={18} className="product-arrow" />
      </Link>)}
    </nav>
    <nav className="quick row wrap" aria-label="Acesso rápido">
      <strong>Acesso rápido</strong>
      <Link to="/atlas/municipios"><MapPinned size={15} /> Atlas municipal</Link>
      <Link to="/solucoes"><Boxes size={15} /> Soluções setoriais</Link>
      <Link to="/atlas/linha-do-tempo"><Clock3 size={15} /> Eventos</Link>
      {analyst && <Link to="/data?view=import"><FileInput size={15} /> Importar série</Link>}
      <Link to="/workflows?tab=pending"><MessagesSquare size={15} /> Aprovações</Link>
      <Link to="/governance"><ShieldCheck size={15} /> Governança</Link>
    </nav>
    <ErrorBox error={stats.error} />
    {stats.data && <footer className="row wrap spread">
      <span>{fmtInt(stats.data.events)} eventos · {fmtInt(stats.data.indicators)} indicadores</span>
      <span>Mirante v{stats.data.version}</span>
    </footer>}
  </div>;
}
