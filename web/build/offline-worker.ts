import { createHash } from "node:crypto";
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { build, type Plugin } from "vite";

/** Builds src/offline/sw.ts into /sw.js, holding the list of the app's files and a version made
 * of their contents: any change in the app changes the worker, so the browser installs it. */
export function offlineWorker(): Plugin {
  let root = "";
  let publicDir = "";
  return {
    name: "offline-worker",
    apply: "build",
    configResolved(config) {
      ({ root, publicDir } = config);
    },
    generateBundle: {
      // After Vite has added index.html.
      order: "post",
      async handler(_, bundle) {
        const contents = new Map<string, string | Uint8Array>();
        for (const file of Object.values(bundle)) {
          contents.set(file.fileName, file.type === "chunk" ? file.code : file.source);
        }
        // The files of public/, which Vite copies without listing them: all at its top.
        for (const name of readdirSync(publicDir)) {
          contents.set(name, readFileSync(join(publicDir, name)));
        }
        const version = createHash("sha256");
        for (const [name, content] of contents) version.update(name).update(content);
        // The page is asked for as "/".
        const files = [...contents.keys()].map((n) => (n === "index.html" ? "/" : `/${n}`));

        const built = await build({
          configFile: false,
          root,
          publicDir: false,
          logLevel: "warn",
          define: {
            SHELL_FILES: JSON.stringify(files),
            SHELL_VERSION: JSON.stringify(version.digest("hex").slice(0, 12)),
          },
          build: { write: false, rollupOptions: { input: join(root, "src/offline/sw.ts") } },
        });
        const chunks = [built].flat().flatMap((one) => ("output" in one ? one.output : []));
        const [worker] = chunks;
        if (chunks.length !== 1 || worker?.type !== "chunk") {
          throw new Error("The service worker must build into a single file.");
        }
        this.emitFile({ type: "asset", fileName: "sw.js", source: worker.code });
      },
    },
  };
}
