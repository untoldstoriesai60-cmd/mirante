import { getToken } from "./auth";

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

async function headers(json = true): Promise<Record<string, string>> {
  const h: Record<string, string> = {};
  if (json) h["Content-Type"] = "application/json";
  const t = await getToken();
  if (t) h["Authorization"] = `Bearer ${t}`;
  return h;
}

async function handle<T>(r: Response): Promise<T> {
  if (!r.ok) {
    let msg = r.statusText;
    try {
      const body = await r.json();
      msg = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail ?? body);
    } catch {
      /* corpo não-JSON */
    }
    throw new ApiError(r.status, msg);
  }
  if (r.status === 204) return undefined as T;
  return r.json() as Promise<T>;
}

/** Pedido de checkpoint (HTTP 428): dados com controle sensível exigem finalidade e base legal registradas. */
export interface CheckpointRequest {
  checkpoint: string;
  label: string;
  message: string;
  purposes: Record<string, string>;
  legal_bases: Record<string, string>;
}

let checkpointHandler: ((req: CheckpointRequest) => Promise<boolean>) | undefined;

/** A interface registra aqui o diálogo que pede a finalidade. Sem ele, o 428 volta como erro comum. */
export function onCheckpointRequired(handler?: (req: CheckpointRequest) => Promise<boolean>) {
  checkpointHandler = handler;
}

async function send<T>(make: () => Promise<Response>): Promise<T> {
  const r = await make();
  if (r.status === 428 && checkpointHandler) {
    let detail: unknown;
    try {
      detail = (await r.clone().json()).detail;
    } catch {
      /* corpo não-JSON */
    }
    if (detail && typeof detail === "object" && "checkpoint" in detail &&
        await checkpointHandler(detail as CheckpointRequest)) {
      return handle<T>(await make());
    }
  }
  return handle<T>(r);
}

/** POST com corpo de texto (por exemplo, mensagens HL7 v2). Devolve o texto da resposta. */
export async function postText(path: string, body: string, contentType = "text/plain") {
  const r = await fetch(`/api${path}`, { method: "POST", headers: { ...(await headers(false)), "Content-Type": contentType }, body });
  const text = await r.text();
  if (!r.ok) throw new ApiError(r.status, text || r.statusText);
  return text;
}

export const api = {
  get: async <T,>(path: string, params?: Record<string, string | number | boolean | undefined>) => {
    const qs = params
      ? "?" +
        new URLSearchParams(
          Object.entries(params)
            .filter(([, v]) => v !== undefined && v !== "")
            .map(([k, v]) => [k, String(v)]),
        ).toString()
      : "";
    return send<T>(async () => fetch(`/api${path}${qs}`, { headers: await headers(false) }));
  },
  post: async <T,>(path: string, body?: unknown) =>
    send<T>(async () => fetch(`/api${path}`, { method: "POST", headers: await headers(), body: JSON.stringify(body ?? {}) })),
  put: async <T,>(path: string, body?: unknown) =>
    send<T>(async () => fetch(`/api${path}`, { method: "PUT", headers: await headers(), body: JSON.stringify(body ?? {}) })),
  patch: async <T,>(path: string, body?: unknown) =>
    send<T>(async () => fetch(`/api${path}`, { method: "PATCH", headers: await headers(), body: JSON.stringify(body ?? {}) })),
  del: async <T,>(path: string) => send<T>(async () => fetch(`/api${path}`, { method: "DELETE", headers: await headers(false) })),

  /** POST com resposta Server-Sent Events (usado pelo Copiloto). */
  stream: async (path: string, body: unknown, onEvent: (event: string, data: unknown) => void, signal?: AbortSignal) => {
    const r = await fetch(`/api${path}`, { method: "POST", headers: await headers(), body: JSON.stringify(body), signal });
    if (!r.ok || !r.body) throw new ApiError(r.status, r.statusText);
    const reader = r.body.getReader();
    const dec = new TextDecoder();
    let buf = "";
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      buf += dec.decode(value, { stream: true });
      let idx;
      while ((idx = buf.indexOf("\n\n")) >= 0) {
        const block = buf.slice(0, idx);
        buf = buf.slice(idx + 2);
        let ev = "message";
        let data = "";
        for (const line of block.split("\n")) {
          if (line.startsWith("event: ")) ev = line.slice(7);
          else if (line.startsWith("data: ")) data += line.slice(6);
        }
        onEvent(ev, data ? JSON.parse(data) : null);
      }
    }
  },
};
