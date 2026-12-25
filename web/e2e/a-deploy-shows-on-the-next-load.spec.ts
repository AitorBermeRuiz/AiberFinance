import { readFile } from "node:fs/promises";
import { createServer, type Server } from "node:http";
import type { AddressInfo } from "node:net";
import { extname, join } from "node:path";
import type { APIRequestContext } from "@playwright/test";
import { expect, SERVICE, test } from "./test.ts";

test.use({ serviceWorkers: "allow" });

const DIST = join(import.meta.dirname, "..", "dist");
const types: Record<string, string> = {
  ".html": "text/html",
  ".js": "text/javascript",
  ".css": "text/css",
  ".svg": "image/svg+xml",
};

/** Serves the built app and passes /api on, as the web container does. deploy() puts a new
 * version in its place: another title, and the worker that goes with it. */
async function webServer(service: APIRequestContext) {
  let version = "";
  let state: "up" | "login" | "hangs" | "unreachable" = "up";
  const server: Server = createServer(async (request, response) => {
    if (state === "unreachable") return response.writeHead(502).end();
    // As a network that drops what is sent: no answer and no failure.
    if (state === "hangs") return;
    if (request.url === "/login") {
      response.writeHead(200, { "Content-Type": "text/html" });
      return response.end("<title>Entrar</title>");
    }
    if (state === "login") return response.writeHead(302, { Location: "/login" }).end();
    const path = request.url === "/" ? "/index.html" : (request.url ?? "");
    if (path.startsWith("/api/")) {
      const answer = await service.get(SERVICE + path);
      response.writeHead(answer.status(), { "Content-Type": "application/json" });
      response.end(await answer.body());
      return;
    }
    const file = await readFile(join(DIST, path)).catch(() => null);
    if (file === null) return response.writeHead(404).end();
    response.writeHead(200, { "Content-Type": types[extname(path)] ?? "application/octet-stream" });
    if (path === "/index.html") {
      response.end(file.toString().replace("<title>", `<title>${version}`));
    } else if (path === "/sw.js") {
      response.end(file.toString().replace(/shell-|data-/g, `$&${version}`));
    } else response.end(file);
  });
  await new Promise<void>((resolve) => server.listen(0, "127.0.0.1", resolve));
  return {
    url: `http://127.0.0.1:${(server.address() as AddressInfo).port}/`,
    deploy: (name: string) => {
      version = name;
    },
    /** unreachable: what the private network's proxy answers while the containers are down. */
    become: (next: typeof state) => {
      state = next;
    },
    stop: () => {
      server.closeAllConnections();
      return new Promise((resolve) => server.close(resolve));
    },
  };
}

test("after a deploy the next load is the new version, and so is the next one offline", async ({
  page,
  request,
}) => {
  test.slow(); // It waits for a network that does not answer.
  const web = await webServer(request);
  try {
    await page.goto(web.url);
    await page.evaluate(() => navigator.serviceWorker.ready);
    await page.reload();
    await expect(page).toHaveTitle("AiberFinance");

    web.deploy("Nueva ");
    await page.reload();
    await expect(page).toHaveTitle("Nueva AiberFinance");
    // Once its data is kept too, the new version's copy takes the place of the old one's.
    const shells = () => caches.keys().then((names) => names.filter((n) => n.startsWith("shell-")));
    await expect
      .poll(() => page.evaluate(shells), { timeout: 20_000 })
      .toEqual([expect.stringContaining("Nueva")]);

    // A login put in front is reached, not hidden by the copy.
    web.become("login");
    await page.reload();
    await expect(page).toHaveTitle("Entrar");

    web.become("unreachable");
    await page.goto(web.url);
    await opensOffline();
    web.become("hangs");
    await opensOffline();
  } finally {
    await web.stop();
  }

  // The phone still has a network: it is the server that does not answer.
  await opensOffline();

  async function opensOffline() {
    await page.reload();
    await expect(page).toHaveTitle("Nueva AiberFinance");
    await expect(page.getByRole("status").filter({ hasText: "Sin conexión" })).toBeVisible({
      timeout: 15_000,
    });
    await expect(page.getByRole("heading", { level: 1, name: "Resumen" })).toBeVisible({
      timeout: 15_000,
    });
  }
});
