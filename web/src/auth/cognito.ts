import { InMemoryWebStorage, UserManager, WebStorageStateStore } from "oidc-client-ts";
import type { Auth } from ".";

const SIGNED_IN = "xop.signedIn";
const RENEW_BEFORE_SECONDS = 60;

/** Only a path of this site. */
export function returnPath(state: unknown): string {
  return typeof state === "string" && /^\/(?![/\\])/.test(state) ? state : "/";
}

/**
 * Cognito Managed Login with PKCE. Tokens stay in memory. After a reload the session
 * cookie of Cognito signs the user in again without a question.
 */
export function cognitoAuth(issuer: string, clientId: string, loginUrl: string): Auth {
  const manager = new UserManager({
    authority: issuer,
    client_id: clientId,
    redirect_uri: `${location.origin}/auth/callback`,
    scope: "openid email profile",
    metadata: {
      issuer,
      authorization_endpoint: `${loginUrl}/oauth2/authorize`,
      token_endpoint: `${loginUrl}/oauth2/token`,
      revocation_endpoint: `${loginUrl}/oauth2/revoke`,
    },
    userStore: new WebStorageStateStore({ store: new InMemoryWebStorage() }),
    stateStore: new WebStorageStateStore({ store: sessionStorage }),
    automaticSilentRenew: false, // token() does it
  });
  // One at a time: a refresh token works only once.
  let renewal: Promise<string | null> | null = null;

  async function renew(): Promise<string | null> {
    try {
      return (await manager.signinSilent())?.access_token ?? null;
    } catch {
      return null;
    }
  }

  const signIn = () =>
    manager.signinRedirect({ state: location.pathname === "/auth/callback" ? "/" : location.pathname });

  return {
    isDev: false,
    async start() {
      if (location.pathname === "/auth/callback") {
        try {
          const user = await manager.signinRedirectCallback();
          localStorage.setItem(SIGNED_IN, "1");
          history.replaceState(null, "", returnPath(user.state));
          return "signed-in";
        } catch {
          localStorage.removeItem(SIGNED_IN);
          history.replaceState(null, "", "/");
          return "failed";
        }
      }
      if (!localStorage.getItem(SIGNED_IN)) return "signed-out";
      await signIn();
      return "redirecting";
    },
    signIn,
    async signOut() {
      localStorage.removeItem(SIGNED_IN);
      await manager.revokeTokens(["refresh_token"]).catch(() => undefined);
      await manager.removeUser();
      const query = new URLSearchParams({ client_id: clientId, logout_uri: `${location.origin}/` });
      location.assign(`${loginUrl}/logout?${query}`);
    },
    async token(force = false) {
      const user = await manager.getUser();
      if (!user) return null;
      if (!force && (user.expires_in ?? 0) > RENEW_BEFORE_SECONDS) return user.access_token;
      renewal ??= renew().finally(() => (renewal = null));
      return renewal;
    },
  };
}
