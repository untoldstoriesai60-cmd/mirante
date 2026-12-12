import Keycloak from "keycloak-js";

/** A configuração de login vem da API em tempo de execução (MIRANTE_AUTH_ENABLED etc.). */
export let LOCAL_MAPS = true;
export let AUTH_ENABLED = false;
let kc: Keycloak | null = null;

export async function initAuth(): Promise<void> {
  const cfg = (await fetch("/api/auth/config").then((r) => r.json())) as {
    enabled: boolean; url: string; realm: string; client_id: string; idp_hint?: string; local_maps?: boolean;
  };
  LOCAL_MAPS = !!cfg.local_maps;
  if (!cfg.enabled) return;
  AUTH_ENABLED = true;
  kc = new Keycloak({ url: cfg.url, realm: cfg.realm, clientId: cfg.client_id });
  const options = { pkceMethod: "S256" as const, checkLoginIframe: false };
  if (cfg.idp_hint) {
    if (!(await kc.init(options))) await kc.login({ idpHint: cfg.idp_hint });
  } else {
    await kc.init({ ...options, onLoad: "login-required" });
  }
  setInterval(() => kc?.updateToken(60).catch(() => kc?.login({ idpHint: cfg.idp_hint || undefined })), 30_000);
}

export async function getToken(): Promise<string | undefined> {
  if (!kc) return undefined;
  await kc.updateToken(30).catch(() => kc?.login());
  return kc.token;
}

export function logout(): void {
  kc?.logout({ redirectUri: window.location.origin });
}
