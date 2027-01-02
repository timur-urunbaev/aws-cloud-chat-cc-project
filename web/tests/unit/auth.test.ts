import { expect, test, vi } from "vitest";
import { ApiError, onSignedOut, request } from "../../src/api/client";
import { auth } from "../../src/auth";
import { returnPath } from "../../src/auth/cognito";

test.each([
  ["/c/1", "/c/1"],
  ["//evil.example", "/"],
  ["/\\evil.example", "/"],
  ["https://evil.example", "/"],
  [undefined, "/"],
])("after the sign-in %s leads to %s", (state, path) => {
  expect(returnPath(state)).toBe(path);
});

test("an old token is renewed once", async () => {
  vi.spyOn(auth, "token").mockImplementation((renew) => Promise.resolve(renew ? "new" : "old"));
  const fetch = vi.spyOn(globalThis, "fetch").mockImplementation((_, init) =>
    Promise.resolve(
      new Response("{}", {
        status: new Headers(init?.headers).get("Authorization") === "Bearer new" ? 200 : 401,
      }),
    ),
  );
  expect((await request("/me")).status).toBe(200);
  expect(fetch).toHaveBeenCalledTimes(2);
});

test("a session that cannot be renewed ends", async () => {
  const signedOut = vi.fn();
  onSignedOut(signedOut);
  vi.spyOn(auth, "token").mockImplementation((renew) => Promise.resolve(renew ? null : "old"));
  vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response("", { status: 401 }));
  await expect(request("/me")).rejects.toEqual(new ApiError(401, "unauthorized"));
  expect(signedOut).toHaveBeenCalledOnce();
});
