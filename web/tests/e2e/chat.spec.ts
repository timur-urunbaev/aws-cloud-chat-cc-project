import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

const isMobile = () => test.info().project.name === "mobile";
const input = (page: Page) => page.getByLabel("Сообщение");
const questions = (page: Page) => page.getByText("Вы:");

async function signIn(page: Page) {
  await page.goto("/");
  await page.getByText("Русский").click();
  await page.getByLabel("Имя (латиницей)").fill(`e2e-${crypto.randomUUID().slice(0, 8)}`);
  await page.getByRole("button", { name: "Войти" }).click();
  await expect(page.getByText("Чем помочь сегодня?")).toBeVisible();
}

async function openNewChat(page: Page) {
  if (isMobile()) await page.getByRole("link", { name: "Начать новый чат…" }).click();
}

async function ask(page: Page, text: string) {
  await input(page).fill(text);
  await page.getByRole("button", { name: "Отправить" }).click();
}

const replied = (page: Page) => expect(page.getByRole("status")).toHaveText("Ответ готов");

test.beforeEach(({ page }) => signIn(page));

test("a question, the mascot at work, the reply and the history", async ({ page }) => {
  await openNewChat(page);
  await ask(page, "Салом");
  await expect(page.locator('.mascot[data-state="busy"]')).toBeVisible();
  await expect(page.locator(".prose")).not.toBeEmpty();
  await expect(page.locator('.mascot[data-state="busy"]')).toHaveCount(0);
  await replied(page);
  await expect(page.getByRole("heading", { level: 1 })).not.toHaveText("Новый чат"); // the title comes later
  const reply = await page.locator(".prose").innerText();

  await page.reload();
  await expect(page.locator(".prose")).toHaveText(reply);
  await expect(questions(page)).toHaveCount(1);

  if (isMobile()) await page.getByRole("link", { name: "Назад" }).click();
  await expect(page.locator('a[href^="/c/"]')).toHaveCount(1);
  const overflow = () => page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  expect(await overflow()).toBeLessThanOrEqual(0);
  const card = await page.locator('a[href^="/c/"]').boundingBox();
  expect(card!.x + card!.width).toBeLessThanOrEqual(page.viewportSize()!.width);
});

test("a question about a taxi asks the service", async ({ page }) => {
  // After a start the registry needs a few seconds to find the tools.
  const token = await (await page.request.get("/dev/token?name=e2e-registry")).text();
  const health = async () => {
    const response = await page.request.get("/api/registry/services?q=yandex-go", {
      headers: { Authorization: `Bearer ${token}` },
    });
    return ((await response.json()) as { health: string }[])[0]?.health;
  };
  await expect.poll(health, { timeout: 15_000 }).toBe("healthy");

  await openNewChat(page);
  await ask(page, "Сколько стоит такси до Чорсу?");
  const row = page.getByRole("list", { name: "Использованные сервисы" }).getByRole("listitem");
  await expect(row).toHaveText("Yandex Go · цена поездки");
  await expect(row).toHaveAttribute("data-state", "done");
  await replied(page);
  await page.reload();
  await expect(row).toHaveAttribute("data-state", "done");
  await expect(page.locator(".prose")).not.toBeEmpty();
  expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);
});

test("a lost connection is repeated without a second question", async ({ page }) => {
  await openNewChat(page);
  await page.route("**/messages", async (route) => {
    const response = await route.fetch();
    await route.fulfill({ response, body: (await response.text()).split("event: done")[0] });
  });
  await ask(page, "Салом");
  await expect(page.getByText("Связь прервалась")).toBeVisible();
  await page.unroute("**/messages");
  await page.getByRole("button", { name: "Повторить" }).click();
  await replied(page);
  await expect(page.getByText("Связь прервалась")).toHaveCount(0);
  await page.reload();
  await expect(page.locator(".prose")).toHaveCount(1);
  await expect(questions(page)).toHaveCount(1);
});

test("without internet the text stays in the field", async ({ page, context }) => {
  await openNewChat(page);
  await context.setOffline(true);
  await ask(page, "Салом");
  await expect(page.getByText("Нет связи")).toBeVisible();
  await expect(input(page)).toHaveValue("Салом");
});

test("a reply can be stopped", async ({ page }) => {
  await openNewChat(page);
  await ask(page, "Расскажи длинную историю");
  await expect(page.locator(".prose")).not.toBeEmpty();
  await page.getByRole("button", { name: "Остановить ответ" }).click();
  await expect(page.getByText("Ответ остановлен")).toBeVisible();
  await page.reload();
  await expect(page.getByText("Ответ остановлен")).toBeVisible();
});

test("rename and delete", async ({ page }) => {
  await openNewChat(page);
  await ask(page, "Салом");
  await replied(page);
  const menu = page.getByRole("main").getByRole("button", { name: /Действия с чатом/ });
  await menu.click();
  await page.getByRole("menuitem", { name: "Переименовать" }).click();
  await page.getByLabel("Название чата").fill("Плов на обед");
  await page.getByRole("button", { name: "Сохранить" }).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Плов на обед");
  await menu.click();
  await page.getByRole("menuitem", { name: "Удалить" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Удалить" }).click();
  await expect(page).toHaveURL("/");
  await expect(page.getByText("Здесь появятся ваши чаты.")).toBeVisible();
});

test("language and name are kept, sign-out works", async ({ page }) => {
  await page.getByRole("link", { name: "Настройки" }).click();
  await page.getByLabel("Ваше имя").fill("Timur");
  await page.getByRole("button", { name: "Сохранить" }).click();
  await expect(page.getByRole("button", { name: "Сохранить" })).toBeDisabled();
  await page.getByText("O‘zbekcha").click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Sozlamalar");
  await page.goto("/");
  await expect(page.getByText("Salom, Timur!")).toBeVisible();
  await page.goto("/settings");
  await page.getByRole("button", { name: "Chiqish" }).click();
  await expect(page.getByRole("button", { name: "Kirish" })).toBeVisible();
});

test("a chat that does not exist", async ({ page }) => {
  await page.goto(`/c/${crypto.randomUUID()}`);
  await expect(page.getByText("Такой чат не найден")).toBeVisible();
});

test("no accessibility problems", async ({ page }) => {
  const check = async () => expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);
  await check();
  await openNewChat(page);
  await ask(page, "Салом");
  await replied(page);
  await check();
  await page.goto("/settings");
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await check();
});
