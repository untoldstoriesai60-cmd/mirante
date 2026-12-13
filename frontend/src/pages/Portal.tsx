import { Link } from "react-router-dom";
import {
  ArrowRight,
  ChevronRight,
  Clock3,
  FileInput,
  MapPinned,
  MessagesSquare,
  ShieldCheck,
  Boxes,
} from "lucide-react";
import { api } from "../lib/api";
import { useAsync, useCanAnalyze } from "../lib/hooks";
import { fmtInt, fmtDateTime } from "../lib/format";
import type { Overview } from "../lib/products";
import { useInstallation, visibleProducts } from "../lib/installation";
import type { Projects } from "../lib/cases";
import { ErrorBox, Loading } from "../components/ui";

export default function Portal() {
  const stats = useAsync(() => api.get<Overview>("/platform/overview"), [], 60000);
  const access = useAsync(() => api.get<Projects>("/projects"));
  const analyst = useCanAnalyze();
  const { data: inst } = useInstallation();
  return (
    <div className="portal">
      <header>
        <h1>Áreas de trabalho</h1>
      </header>
      <div className="directory">
        <div>
          <nav className="product-list" aria-label="Produtos">
            {visibleProducts(inst).map((p) => (
              <Link key={p.id} to={p.items[0].path} aria-label={`Abrir ${p.name}`}>
                <p.icon size={24} strokeWidth={1.6} />
                <div>
                  <h2>{p.name}</h2>
                  <p>{p.description}</p>
                </div>
                <ArrowRight size={18} />
              </Link>
            ))}
          </nav>
          <ErrorBox error={stats.error} />
          {stats.data && (
            <section className="inventory">
              <h3>Dados da instalação</h3>
              <dl>
                {[
                  ["Eventos", stats.data.events],
                  ["Indicadores", stats.data.indicators],
                  ["Coletas em fila", stats.data.queued],
                  ["Em execução", stats.data.running],
                ].map(([label, amount]) => (
                  <div key={label}>
                    <dt>{label}</dt>
                    <dd>{fmtInt(Number(amount))}</dd>
                  </div>
                ))}
              </dl>
            </section>
          )}
        </div>
        <aside>
          <section>
            <h3>Projetos</h3>
            <ErrorBox error={access.error} />
            {access.loading ? (
              <Loading />
            ) : (
              <div className="project-index">
                {access.data?.projects.map((p) => (
                  <Link key={p.id} to={"/atlas?project=" + p.id}>
                    <span>{p.name}</span>
                    <small>{p.demo ? "Demonstração" : p.can_edit ? "Edição" : "Leitura"}</small>
                    <ChevronRight size={15} />
                  </Link>
                ))}
                {!access.data?.projects.length && !access.error && <p>Sem projetos disponíveis.</p>}
              </div>
            )}
          </section>
          <section>
            <h3>Acesso rápido</h3>
            <nav className="quick" aria-label="Acesso rápido">
              <Link to="/atlas/municipios">
                <MapPinned />
                Atlas municipal
              </Link>
              <Link to="/solucoes">
                <Boxes />
                Soluções setoriais
              </Link>
              <Link to="/atlas/linha-do-tempo">
                <Clock3 />
                Eventos
              </Link>
              {analyst && (
                <Link to="/data?view=import">
                  <FileInput />
                  Importar série
                </Link>
              )}
              <Link to="/workflows?tab=pending">
                <MessagesSquare />
                Aprovações
              </Link>
              <Link to="/governance">
                <ShieldCheck />
                Governança
              </Link>
            </nav>
          </section>
        </aside>
      </div>
      {stats.data && (
        <footer>
          <span>Mirante {stats.data.version}</span>
          <span>Consulta em {fmtDateTime(stats.data.checked_at)}</span>
        </footer>
      )}
    </div>
  );
}
