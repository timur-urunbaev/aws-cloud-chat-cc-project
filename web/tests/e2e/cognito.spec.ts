import { createHash } from "node:crypto";
import { expect, test, type Page } from "@playwright/test";
import { COGNITO, COGNITO_URL } from "../../playwright.config";

// The sign-in of the site in AWS, against a made-up Cognito.
test.skip(({ isMobile }) => isMobile, "the same on a phone");
test.use({ baseURL: COGNITO_URL });

const jwt = (claims: object) =>
  ["{}", JSON.stringify(claims), ""].map((part) => Buffer.from(part).toString("base64url")).join(".");

/** Each access token is `access-1`, `access-2`… The API accepts only the last one. */
async function fakeCognito(page: Page, { expiresIn = 3600 } = {}) {
  const calls = { authorize: 0, grants: [] as string[], logout: "", revoked: 0 };
  let challenge = "";
  await page.route(`${COGNITO.VITE_COGNITO_LOGIN_URL}/**`, async (route) => {
    const url = new URL(route.request().url());
    const form = new URLSearchParams(route.request().postData() ?? "");
    const headers = { "Access-Control-Allow-Origin": "*" };
    if (url.pathname === "/oauth2/authorize") {
      calls.authorize++;
      challenge = url.searchParams.get("code_challenge")!;
      const back = new URL(url.searchParams.get("redirect_uri")!);
      back.search = String(new URLSearchParams({ code: "the-code", state: url.searchParams.get("state")! }));
      return route.fulfill({ status: 302, headers: { Location: back.href } });
    }
    if (url.pathname === "/oauth2/token") {
      calls.grants.push(form.get("grant_type")!);
      if (form.get("grant_type") === "authorization_code") {
        const verifier = form.get("code_verifier")!;
        expect(createHash("sha256").update(verifier).digest("base64url")).toBe(challenge);
      } else {
        // Each refresh token works once.
        expect(form.get("refresh_token")).toBe(`refresh-${calls.grants.length - 1}`);
      }
      const n = calls.grants.length;
      const json = {
        access_token: `access-${n}`,
        refresh_token: `refresh-${n}`,
        id_token: jwt({ sub: "1", iss: COGNITO.VITE_COGNITO_ISSUER, aud: COGNITO.VITE_COGNITO_CLIENT_ID }),
        token_type: "Bearer",
        expires_in: n === 1 ? expiresIn : 3600,
      };
      return route.fulfill({ json, headers });
    }
    if (url.pathname === "/oauth2/revoke") {
      calls.revoked++;
      return route.fulfill({ status: 200, headers });
    }
    calls.logout = url.searchParams.get("logout_uri")!;
    return route.fulfill({ status: 302, headers: { Location: calls.logout } });
  });
  await page.route(
    (url) => url.pathname.startsWith("/api/"),
    (route) => {
      const valid = route.request().headers()["authorization"] === `Bearer access-${calls.grants.length}`;
      if (!valid) return route.fulfill({ status: 401, json: { code: "unauthorized", message: "" } });
      return route.request().url().includes("/me")
        ? route.fulfill({ json: { id: "1", display_name: "Timur", language: "ru", role: "user" } })
        : route.fulfill({ json: { items: [], next_cursor: null } });
    },
  );
  return calls;
}

const greeting = (page: Page) => page.getByText("Салом, Timur!");

test("sign-in, reload and sign-out", async ({ page }) => {
  const calls = await fakeCognito(page);
  await page.goto("/");
  expect(calls.authorize).toBe(0);
  await page.getByRole("button", { name: "Войти" }).click();
  await expect(greeting(page)).toBeVisible();
  await expect(page).toHaveURL("/");

  await page.goto("/settings");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Настройки");
  await expect(page).toHaveURL("/settings");
  expect(calls.authorize).toBe(2);
  const stored = await page.evaluate(() => JSON.stringify([{ ...localStorage }, { ...sessionStorage }]));
  expect(stored).not.toMatch(/access-|refresh-/);

  await page.getByRole("button", { name: "Выйти" }).click();
  await expect(page.getByRole("button", { name: "Войти" })).toBeVisible();
  expect(calls.revoked).toBe(1);
  expect(calls.logout).toBe(`${COGNITO_URL}/`);
  await page.reload();
  await expect(page.getByRole("button", { name: "Войти" })).toBeVisible();
});

test("an old token is renewed without a question", async ({ page }) => {
  const calls = await fakeCognito(page, { expiresIn: 30 });
  await page.goto("/");
  await page.getByRole("button", { name: "Войти" }).click();
  await expect(greeting(page)).toBeVisible();
  await expect(page.getByText("Здесь появятся ваши чаты.")).toBeVisible();
  expect(calls.grants).toEqual(["authorization_code", "refresh_token"]);
});

test("a sign-in that failed does not start again by itself", async ({ page }) => {
  const calls = await fakeCognito(page);
  await page.goto("/auth/callback?error=access_denied&state=unknown");
  await expect(page.getByText("Не удалось войти")).toBeVisible();
  await expect(page).toHaveURL("/");
  expect(calls.authorize).toBe(0);
});
