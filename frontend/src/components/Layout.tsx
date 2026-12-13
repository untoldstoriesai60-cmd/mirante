import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link, Outlet, useLocation, useNavigate } from "react-router-dom";
import { ChevronRight, ChevronDown, Grid2X2, LogOut, Menu, Search, X } from "lucide-react";
import { api } from "../lib/api";
import { AUTH_ENABLED, logout } from "../lib/auth";
import { useAsync } from "../lib/hooks";
import { activeItem, type Product } from "../lib/products";
import { blockedBy, useInstallation, visibleProducts } from "../lib/installation";
import type { Status } from "../lib/types";
import { ErrorBox, Loading } from "./ui";
import CheckpointDialog from "./CheckpointDialog";

const roleNames: Record<string, string> = { admin: "Administrador", analyst: "Analista", viewer: "Leitor" };
const shortcut = /Mac|iPhone|iPad/.test(navigator.platform) ? "⌘ K" : "Ctrl K";

function Brand() {
  return (
    <Link to="/" className="brand" aria-label="Mirante · Início">
      <img src="/mirante.svg" alt="" width={35} height={35} />
      <strong>Mirante</strong>
    </Link>
  );
}

function Navigation({ product }: { product: Product }) {
  const { pathname } = useLocation();
  const current = activeItem(product, pathname);
  return (
    <nav aria-label={product.name} className="nav-group">
      <span className="nav-title">{product.category}</span>
      {product.items.map((item) => (
        <Link
          key={item.path}
          to={item.path}
          aria-current={item === current ? "page" : undefined}
          className={`nav-item${current === item ? " active" : ""}`}
        >
          <item.icon size={17} /> {item.name}
        </Link>
      ))}
    </nav>
  );
}

function Switcher({ product, list, mobile = false }: { product: Product; list: Product[]; mobile?: boolean }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const location = useLocation();
  useEffect(() => {
    dialog.current?.close();
  }, [location.key]);
  return (
    <>
      <button
        className={mobile ? "mobile-switch" : "product-switch"}
        aria-label={mobile ? "Abrir navegação" : "Trocar produto"}
        aria-haspopup="dialog"
        onClick={() => dialog.current?.showModal()}
      >
        {mobile ? <Menu size={18} /> : <product.icon size={19} />}
        {product.name}
        {!mobile && <ChevronDown size={16} />}
      </button>
      <dialog
        className="chooser"
        ref={dialog}
        aria-label="Navegação do Mirante"
        onClick={(e) => {
          if (e.target === dialog.current) dialog.current.close();
        }}
      >
        <div className="stack">
          <div className="row spread">
            <Brand />
            <button className="btn btn-ghost" aria-label="Fechar" onClick={() => dialog.current?.close()}>
              <X size={17} />
            </button>
          </div>
          {mobile && <Navigation product={product} />}
          <div>
            <div className="nav-title">Trocar produto</div>
            {list.map((p) => (
              <Link key={p.id} className="product-pick" data-product={p.id} to={p.items[0].path}>
                <p.icon size={21} />
                <div>
                  <strong>{p.name}</strong>
                  <small>{p.category}</small>
                </div>
                <ChevronRight size={15} />
              </Link>
            ))}
          </div>
          <Link to="/" className="nav-item">
            <Grid2X2 size={16} /> Todos os produtos
          </Link>
        </div>
      </dialog>
    </>
  );
}

export default function Layout() {
  const nav = useNavigate();
  const { pathname } = useLocation();
  const { data: inst, done } = useInstallation();
  const list = visibleProducts(inst);
  const product = list.find((p) => activeItem(p, pathname));
  const blocked = blockedBy(inst, pathname);
  const main = useRef<HTMLElement>(null);
  const [q, setQ] = useState("");
  const search = useRef<HTMLInputElement>(null);
  useEffect(() => {
    const focus = (e: KeyboardEvent) => {
      if (
        !e.altKey &&
        !e.shiftKey &&
        (e.ctrlKey || e.metaKey) &&
        e.key.toLowerCase() === "k" &&
        !document.querySelector("dialog[open]")
      ) {
        e.preventDefault();
        search.current?.focus();
        search.current?.select();
      }
    };
    window.addEventListener("keydown", focus);
    return () => window.removeEventListener("keydown", focus);
  }, []);
  const me = useAsync(() => api.get<{ username: string; roles: string[] }>("/governance/me"), []);
  const status = useAsync(() => api.get<Status>("/status"), [], 30000);
  useEffect(() => {
    main.current?.scrollTo(0, 0);
    document.title = product
      ? `${activeItem(product, pathname)?.name} · Mirante ${product.name}`
      : "Mirante · Produtos";
  }, [pathname, product]);

  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (q.trim()) {
      nav(`/search?q=${encodeURIComponent(q.trim())}`);
      setQ("");
    }
  };

  return (
    <div className={`shell${product ? "" : " home-shell"}`} data-product={product?.id}>
      {product && (
        <aside className="sidebar">
          <Brand />
          <Switcher product={product} list={list} />
          <Navigation product={product} />
          <div className="sidebar-foot">
            <Link className="nav-item" to="/">
              <Grid2X2 size={16} /> Todos os produtos
            </Link>
          </div>
        </aside>
      )}
      <div className="main">
        <header className="topbar">
          {product ? <Switcher product={product} list={list} mobile /> : <Brand />}
          <form onSubmit={submit} className="search-box" role="search">
            <Search size={16} />
            <input
              ref={search}
              aria-keyshortcuts="Control+k Meta+k"
              aria-label="Pesquisar no Mirante"
              value={q}
              onChange={(e) => setQ(e.target.value)}
              placeholder="Pesquisar no Mirante"
              title="Pesquisar casos, entidades e eventos"
            />
            <kbd aria-hidden="true">{shortcut}</kbd>
          </form>
          <div className="row gap session">
            {status.data && (
              <Link to="/infra" className="status-dot" title="Ver monitoramento">
                <i style={{ background: status.error ? "var(--status-warn)" : "var(--status-ok)" }} />
                {status.error
                  ? "Verificar conexão"
                  : status.data.database.dialect === "postgresql"
                    ? "PostgreSQL"
                    : "SQLite"}
              </Link>
            )}
            {me.data && (
              <span className="user-chip" title={me.data.roles.join(", ")}>
                {me.data.username} · {roleNames[me.data.roles[0]] ?? me.data.roles[0] ?? "sem papel"}
              </span>
            )}
            {AUTH_ENABLED && (
              <button className="btn btn-ghost btn-sm" onClick={logout} title="Sair">
                <LogOut size={15} />
              </button>
            )}
          </div>
        </header>
        <main ref={main} className="content">
          <ErrorBox error={me.error} />
          {!done ? (
            <Loading />
          ) : blocked ? (
            <div className="page">
              <h1>{blocked} não faz parte desta instalação</h1>
              <p className="muted">
                A edição {inst?.edicao_nome} não inclui esta área. Quem administra a instalação pode ligá-la na
                configuração do servidor.
              </p>
              <Link to="/">Voltar aos produtos</Link>
            </div>
          ) : (
            <Outlet context={me.data?.roles ?? []} />
          )}
        </main>
        <CheckpointDialog />
      </div>
    </div>
  );
}
