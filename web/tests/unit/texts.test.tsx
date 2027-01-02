import { cleanup, render } from "@testing-library/react";
import { afterEach, describe, expect, test } from "vitest";
import { matches, periodOf } from "../../src/components/history";
import { unfold } from "../../src/components/HistoryCards";
import { Markdown } from "../../src/components/Markdown";
import { firstLanguage } from "../../src/i18n";
import en from "../../src/i18n/en.json";
import ru from "../../src/i18n/ru.json";
import uz from "../../src/i18n/uz.json";

afterEach(cleanup);

test.each([
  ["ru", ru],
  ["uz", uz],
])("%s has every text with the same values", (_, texts: Record<string, string>) => {
  const values = (text = "") => (text.match(/{{\w+}}/g) ?? []).sort();
  expect(Object.keys(texts).sort()).toEqual(Object.keys(en).sort());
  for (const [key, text] of Object.entries(en)) expect(values(texts[key]), key).toEqual(values(text));
});

test.each([
  [null, ["ru-RU", "en"], "ru"],
  ["en", ["ru"], "en"],
  ["xx", ["de", "fr"], "uz"],
])("first language: saved %s, browser %s → %s", (saved, browser, language) => {
  expect(firstLanguage(saved, browser)).toBe(language);
});

test("history is grouped by the days of the calendar", () => {
  const now = new Date(2027, 0, 1, 0, 30);
  expect(periodOf(new Date(2027, 0, 1, 0, 1), now)).toBe("today");
  expect(periodOf(new Date(2026, 11, 31, 23, 59), now)).toBe("yesterday");
  expect(periodOf(new Date(2026, 11, 30, 23, 59), now)).toBe("earlier");
});

test("search looks for every word in the title and the summary", () => {
  const item = { id: "", title: "Плов на обед", summary: "Три ресторана", updated_at: "" };
  expect(matches(item, "ПЛОВ ресторан")).toBe(true);
  expect(matches(item, "плов такси")).toBe(false);
});

test("cards low on the screen lie in a stack", () => {
  expect(unfold(3, 100, 2000)).toEqual([1, 1, 1]);
  const open = unfold(6, 300, 844);
  expect(open[0]).toBe(1);
  expect(open.at(-1)).toBe(0);
  expect(open).toEqual([...open].sort((a, b) => b - a));
});

describe("a reply cannot do anything by itself", () => {
  test.each([
    ["![x](https://evil.example/?q=secret)", "img"],
    ["<img src=x onerror=alert(1)>", "img"],
    ["<script>alert(1)</script>", "script"],
    ["[x](javascript:alert(1))", "a[href^=javascript]"],
  ])("%s", (text, selector) => {
    expect(render(<Markdown text={text} />).container.querySelector(selector)).toBeNull();
  });
});
