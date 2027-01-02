import type { Block } from "../api/queries";

/** A call of a service, as it is shown. */
export interface ToolRow {
  id: string;
  service: string;
  tool: string;
  state: "running" | "done" | "failed";
}

const SEPARATOR = "__"; // app/tools/catalog.py

/** Of a saved reply. A call without a result was stopped. */
export function toRows(content: Block[]): ToolRow[] {
  const results = new Map(content.map((block) => [block.tool_use_id, block]));
  return content.flatMap((block) => {
    if (block.type !== "tool_use" || !block.id || !block.name) return [];
    const [service = "", tool = ""] = block.name.split(SEPARATOR);
    const result = results.get(block.id);
    return [{ id: block.id, service, tool, state: result && !result.is_error ? "done" : "failed" }];
  });
}

/** The same the other way, for a reply that has just ended and is not loaded again. */
export const toBlocks = (rows: ToolRow[]): Block[] =>
  rows.flatMap(({ id, service, tool, state }) => [
    { type: "tool_use", id, name: service + SEPARATOR + tool },
    ...(state === "running" ? [] : [{ type: "tool_result", tool_use_id: id, is_error: state === "failed" }]),
  ]);

/** Texts before and after a call are separate paragraphs. */
export const toText = (content: Block[]): string =>
  content
    .filter((block) => block.type === "text")
    .map((block) => block.text ?? "")
    .join("\n\n");
