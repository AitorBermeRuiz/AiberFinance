/**
 * `make check | tail` or `git push 2>&1 | tail` reports tail's exit status, so a failed check or
 * push reads as a success. For those commands the shell keeps the first failure in the pipe.
 * Only those: with pipefail, `| head` on any long output would fail on SIGPIPE.
 */
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";

const GATED = /\b(make|git\s+(push|commit))\b/;

export default function (pi: ExtensionAPI) {
  pi.on("tool_call", async (event) => {
    if (event.toolName !== "bash" && event.toolName !== "bash_background") return undefined;
    const input = event.input as { command?: unknown };
    if (typeof input.command === "string" && input.command.includes("|") && GATED.test(input.command)) {
      input.command = `set -o pipefail\n${input.command}`;
    }
    return undefined;
  });
}
