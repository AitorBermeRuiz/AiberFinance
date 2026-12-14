/**
 * The native review takes a full commit id, HEAD or a ref name as its base, and refuses the short
 * id `git log --oneline` prints. A short id is resolved to the full one before the call; one Git
 * cannot resolve is left as written, for the review to refuse.
 */
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";

const SHORT_ID = /^[0-9a-f]{4,39}$/i;

export default function (pi: ExtensionAPI) {
  pi.on("tool_call", async (event, ctx) => {
    if (event.toolName !== "gentle_review_run") return undefined;
    const input = event.input as { baseRef?: unknown; workspaceRoot?: unknown };
    if (typeof input.baseRef !== "string" || !SHORT_ID.test(input.baseRef)) return undefined;
    const cwd = typeof input.workspaceRoot === "string" ? input.workspaceRoot : ctx.cwd;
    const full = await pi.exec("git", ["rev-parse", "--verify", "--end-of-options", `${input.baseRef}^{commit}`],
      { cwd, timeout: 10_000 });
    if (full.code === 0) input.baseRef = full.stdout.trim();
    return undefined;
  });
}
