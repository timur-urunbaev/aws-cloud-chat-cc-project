import { cognitoAuth } from "./cognito";
import { devAuth } from "./dev";

export interface Auth {
  /** The local sign-in by name, without a password. */
  isDev: boolean;
  /** Finishes or restores the sign-in. Runs once, before the first render. */
  start(): Promise<"signed-in" | "signed-out" | "failed" | "redirecting">;
  signIn(name?: string): Promise<void>;
  signOut(): Promise<void>;
  /** An access token, or null when the user has to sign in again. */
  token(renew?: boolean): Promise<string | null>;
}

const { VITE_COGNITO_CLIENT_ID, VITE_COGNITO_ISSUER, VITE_COGNITO_LOGIN_URL } = import.meta.env as Record<
  string,
  string | undefined
>;

export const auth: Auth =
  VITE_COGNITO_CLIENT_ID && VITE_COGNITO_ISSUER && VITE_COGNITO_LOGIN_URL
    ? cognitoAuth(VITE_COGNITO_ISSUER, VITE_COGNITO_CLIENT_ID, VITE_COGNITO_LOGIN_URL)
    : devAuth();
