import { auth } from "../auth";

/** `code` comes from the API. Our own: `network`. */
export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    message = code,
  ) {
    super(message);
  }
}

let signedOut: () => void = () => undefined;
/** Called when the session has ended and cannot be renewed. */
export function onSignedOut(listener: () => void): void {
  signedOut = listener;
}

async function toError(response: Response): Promise<ApiError> {
  const body = (await response.json().catch(() => ({}))) as { code?: string; message?: string };
  return new ApiError(response.status, body.code ?? "internal", body.message);
}

export async function request(path: string, init: RequestInit & { json?: unknown } = {}): Promise<Response> {
  const { json, ...options } = init;
  const attempt = async (renew: boolean): Promise<Response | null> => {
    const token = await auth.token(renew);
    if (!token) return null;
    const headers = new Headers({ Authorization: `Bearer ${token}` });
    if (json !== undefined) headers.set("Content-Type", "application/json");
    return fetch(`/api${path}`, {
      ...options,
      headers,
      body: json === undefined ? null : JSON.stringify(json),
    });
  };
  let response: Response | null;
  try {
    response = await attempt(false);
    if (response?.status === 401) response = await attempt(true);
  } catch {
    throw new ApiError(0, "network");
  }
  if (!response || response.status === 401) {
    signedOut();
    throw new ApiError(401, "unauthorized");
  }
  if (!response.ok) throw await toError(response);
  return response;
}

export async function getJson<T>(path: string, init?: RequestInit & { json?: unknown }): Promise<T> {
  return (await (await request(path, init)).json()) as T;
}
