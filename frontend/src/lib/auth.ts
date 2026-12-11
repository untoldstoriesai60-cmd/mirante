import Keycloak from "keycloak-js";

/** A configuração de login vem da API em tempo de execução (MIRANTE_AUTH_ENABLED etc.). */
export let AUTH_ENABLED = false;
let kc: Keycloak | null = null;

export async function initAuth(): Promise<void> {
  const cfg = (await fetch("/api/auth/config").then((r) => r.json())) as {
    enabled: boolean; url: string; realm: string; client_id: string;
  };
  if (!cfg.enabled) return;
  AUTH_ENABLED = true;
  kc = new Keycloak({ url: cfg.url, realm: cfg.realm, clientId: cfg.client_id });
  await kc.init({ onLoad: "login-required", pkceMethod: "S256", checkLoginIframe: false });
  setInterval(() => kc?.updateToken(60).catch(() => kc?.login()), 30_000);
}

export async function getToken(): Promise<string | undefined> {
  if (!kc) return undefined;
  await kc.updateToken(30).catch(() => kc?.login());
  return kc.token;
}

export function logout(): void {
  kc?.logout({ redirectUri: window.location.origin });
}
