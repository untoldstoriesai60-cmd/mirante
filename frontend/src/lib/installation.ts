import { useEffect, useState } from "react";
import { api } from "./api";
import { products, type Product } from "./products";

export interface InstallationModule {
  chave: string;
  nome: string;
  produto: Product["id"];
  telas: string[];
  ligado: boolean;
  segmentos: string[];
  nota: string;
}

export interface Installation {
  edicao: string;
  edicao_nome: string;
  edicao_descricao: string;
  segmento: "governo" | "empresas";
  segmento_nome: string;
  cliente: string;
  produtos: Product["id"][];
  modulos: InstallationModule[];
  telas_desligadas: string[];
  edicoes: { chave: string; nome: string; segmento: string; produtos: string[]; descricao: string }[];
}

let cached: Promise<Installation> | undefined;
let known: Installation | undefined;

function load() {
  cached ??= api.get<Installation>("/instalacao").then(
    (d) => (known = d),
    (e) => {
      cached = undefined;
      throw e;
    },
  );
  return cached;
}

/**
 * Edição desta instalação. `done` fica verdadeiro quando a resposta chega ou falha; sem resposta, o menu mostra
 * todos os produtos e o servidor decide o que responde.
 */
export function useInstallation() {
  const [data, setData] = useState(known);
  const [done, setDone] = useState(known !== undefined);
  useEffect(() => {
    if (known) return;
    let alive = true;
    load().then(
      (d) => {
        if (alive) {
          setData(d);
          setDone(true);
        }
      },
      () => alive && setDone(true),
    );
    return () => {
      alive = false;
    };
  }, []);
  return { data, done };
}

/** Produtos e telas ligados nesta instalação. */
export function visibleProducts(inst?: Installation): Product[] {
  if (!inst) return products;
  const off = new Set(inst.telas_desligadas);
  return products
    .filter((p) => inst.produtos.includes(p.id))
    .map((p) => ({ ...p, items: p.items.filter((i) => !off.has(i.path)) }))
    .filter((p) => p.items.length > 0);
}

/** Produto ou módulo desligado que cobre o caminho, se houver. */
export function blockedBy(inst: Installation | undefined, pathname: string) {
  if (!inst) return undefined;
  const path = pathname.replace(/\/+$/, "").toLowerCase() || "/";
  const mod = inst.modulos.find((m) => !m.ligado && m.telas.includes(path));
  if (mod) return mod.nome;
  const product = products.find((p) => p.items.some((i) => i.path === path));
  if (product && !inst.produtos.includes(product.id)) return product.name;
  return undefined;
}
