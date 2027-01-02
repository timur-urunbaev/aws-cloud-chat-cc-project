import type { Auth } from ".";

const NAME = "xop.devUser";

/** For the local chat-api with AUTH_MODE=dev. The token comes from vite.config.ts. */
export function devAuth(): Auth {
  let token: string | null = null;
  return {
    isDev: true,
    start: () => Promise.resolve(localStorage.getItem(NAME) ? "signed-in" : "signed-out"),
    signIn(name = "") {
      localStorage.setItem(NAME, name);
      location.reload();
      return Promise.resolve();
    },
    signOut() {
      localStorage.removeItem(NAME);
      location.assign("/");
      return Promise.resolve();
    },
    async token(renew = false) {
      if (!token || renew) {
        const response = await fetch(
          `/dev/token?name=${encodeURIComponent(localStorage.getItem(NAME) ?? "")}`,
        );
        token = response.ok ? await response.text() : null;
      }
      return token;
    },
  };
}
