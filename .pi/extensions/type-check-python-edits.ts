/**
 * Type errors in Python used to surface only in `make check`, after the linters and the whole
 * test suite. After each edit of the service's or the hooks' Python, mypy checks that file
 * (under a second with its cache) and its errors are appended to the edit's result.
 * `.claude/settings.json` does the same for Claude Code.
 */
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { isAbsolute, join, relative } from "node:path";

export default function (pi: ExtensionAPI) {
  pi.on("tool_result", async (event, ctx) => {
    if ((event.toolName !== "edit" && event.toolName !== "write") || event.isError) return undefined;
    const path = (event.input as { path?: unknown }).path;
    if (typeof path !== "string" || !path.endsWith(".py")) return undefined;
    const file = isAbsolute(path) ? path : join(ctx.cwd, path);
    if (!/^(service|scripts)\//.test(relative(ctx.cwd, file))) return undefined;
    const mypy = await pi.exec("uv", ["run", "--locked", "--directory", join(ctx.cwd, "service"), "mypy", file],
      { cwd: ctx.cwd, timeout: 60_000 });
    if (mypy.code === 0) return undefined;
    const report = `mypy found errors after this edit:\n${(mypy.stdout + mypy.stderr).trim()}`;
    return { content: [...event.content, { type: "text", text: report }] };
  });
}
