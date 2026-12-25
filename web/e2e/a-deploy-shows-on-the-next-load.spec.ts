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
 * version in its place: another title, files of another name, and the worker that goes with it. */
async function webServer(service: APIRequestContext) {
  let version = "";
  const named = (text: string) => text.replaceAll("/assets/", `/assets/${version.trim()}`);
  let state:
    | "up"
    | "starting"
    | "page only"
    | "cut off"
    | "stalls"
    | "login"
    | "hangs"
    | "unreachable" = "up";
  const server: Server = createServer(async (request, response) => {
    if (state === "unreachable") return response.writeHead(502).end();
    // As a network that drops what is sent: no answer and no failure.
    if (state === "hangs") return;
    if (request.url === "/login") {
      response.writeHead(200, { "Content-Type": "text/html" });
      return response.end("<title>Entrar</title>");
    }
    if (state === "login") return response.writeHead(302, { Location: "/login" }).end();
    if (state === "page only" && request.url !== "/") return response.destroy();
    const path = request.url === "/" ? "/index.html" : (request.url ?? "");
    if (path.startsWith("/api/")) {
      if (state === "starting") return response.writeHead(502).end();
      // The worker may still be reading as the test ends.
      const answer = await service.get(SERVICE + path).catch(() => null);
      if (answer === null) return response.destroy();
      if (state === "cut off" || state === "stalls") {
        response.writeHead(200, { "Content-Type": "application/json", "Content-Length": "100" });
        response.write("{", () => state === "cut off" && response.destroy());
        return;
      }
      const body = await answer.body().catch(() => "");
      response.writeHead(answer.status(), { "Content-Type": "application/json" });
      response.end(body);
      return;
    }
    const file = await readFile(
      join(DIST, path.replace(/(?<=^\/assets\/)(Rota|Nueva|Otra)/, "")),
    ).catch(() => null);
    if (file === null) return response.writeHead(404).end();
    response.writeHead(200, { "Content-Type": types[extname(path)] ?? "application/octet-stream" });
    if (path === "/index.html") {
      response.end(named(file.toString()).replace("<title>", `<title>${version}`));
    } else if (path === "/sw.js") {
      response.end(named(file.toString()).replace(/shell-(?=[0-9a-f]{12})/, `$&${version}`));
    } else response.end(file);
  });
  await new Promise<void>((resolve) => server.listen(0, "127.0.0.1", resolve));
  return {
    url: `http://127.0.0.1:${(server.address() as AddressInfo).port}/`,
    deploy: (name: string) => {
      version = name;
    },
    /** starting: the web is there and the service is not yet. page only: the page arrives and its
     * files do not. cut off: each answer of the service breaks after its first byte.
     * stalls: it stops there and never ends. unreachable: what the private network's proxy answers while the containers are down. */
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
  context,
  request,
}) => {
  test.slow(); // It waits for a network that does not answer.
  const web = await webServer(request);
  try {
    await page.goto(web.url);
    await page.evaluate(() => navigator.serviceWorker.ready);
    await page.reload();
    await expect(page).toHaveTitle("AiberFinance");

    const leftOpen = await context.newPage();
    await leftOpen.goto(web.url);
    await expect(leftOpen.getByRole("heading", { level: 1, name: "Resumen" })).toBeVisible();

    web.deploy("Nueva ");
    await page.reload();
    await expect(page).toHaveTitle("Nueva AiberFinance");
    // Once its data is kept too, the new version's copy joins the one before's.
    const shells = async () => {
      const at = await navigator.serviceWorker.getRegistration();
      if (at?.installing || at?.waiting || at?.active?.state !== "activated") return [];
      return (await caches.keys()).filter((name) => name.startsWith("shell-"));
    };
    await expect
      .poll(() => page.evaluate(shells), { timeout: 20_000 })
      .toEqual([expect.not.stringContaining("Nueva"), expect.stringContaining("Nueva")]);

    // A login put in front is reached, not hidden by the copy.
    web.become("login");
    await page.reload();
    await expect(page).toHaveTitle("Entrar");

    web.become("unreachable");
    // The page left open on the version before still has its own.
    await leftOpen.getByRole("button", { name: "Presupuesto" }).click();
    await expect(leftOpen.getByRole("status").filter({ hasText: "Sin conexión" })).toBeVisible();
    await expect(leftOpen.locator('[aria-busy="true"]')).toHaveCount(0);
    await expect(leftOpen.getByText(/^No se (ha|han) podido/)).toHaveCount(0);
    await leftOpen.close();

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

test("the version in use before a deploy is the one kept, whatever came between", async ({
  page,
  request,
}) => {
  test.slow(); // It installs five versions, and each reads every screen.
  const web = await webServer(request);
  /** Deploys a version and waits until its worker takes over or fails. */
  const deploy = async (name: string) => {
    web.deploy(name);
    return page.evaluate(async () => {
      const at = await navigator.serviceWorker.ready;
      const ended = new Promise<string>((resolve) =>
        at.addEventListener("updatefound", () => {
          const next = at.installing;
          next?.addEventListener("statechange", () => {
            if (next.state === "activated" || next.state === "redundant") resolve(next.state);
          });
        }),
      );
      await at.update().catch(() => {});
      return ended;
    });
  };
  const shells = async () =>
    (await page.evaluate(() => caches.keys()))
      .filter((name) => name.startsWith("shell-"))
      .map((name) => name.replace(/shell-|[0-9a-f]{12}/g, "").trim())
      .sort();
  try {
    await page.goto(web.url);
    await page.evaluate(() => navigator.serviceWorker.ready);
    await expect.poll(shells).toEqual([""]);

    // One that could not be kept whole was never in use.
    web.become("starting");
    expect(await deploy("Rota ")).toBe("redundant");
    web.become("up");
    expect(await deploy("Nueva ")).toBe("activated");
    expect(await shells()).toEqual(["", "Nueva"]);

    // Nor is the newest the one before, after going back to an older one.
    expect(await deploy("")).toBe("activated");
    expect(await deploy("Otra ")).toBe("activated");
    expect(await shells()).toEqual(["", "Otra"]);
  } finally {
    await web.stop();
  }
});

test("a new page whose script does not arrive opens the version kept, not a blank one", async ({
  page,
  request,
}) => {
  const web = await webServer(request);
  try {
    await page.goto(web.url);
    await page.evaluate(() => navigator.serviceWorker.ready);
    await page.reload();
    await expect(page.getByRole("heading", { level: 1, name: "Resumen" })).toBeVisible();

    web.deploy("Nueva ");
    web.become("page only");
    await page.reload();

    await expect(page).toHaveTitle("AiberFinance");
    await expect(page.getByRole("heading", { level: 1, name: "Resumen" })).toBeVisible();
    await expect(page.getByRole("status").filter({ hasText: "Sin conexión" })).toBeVisible();
  } finally {
    await web.stop();
  }
});

for (const how of ["cut off", "stalls"] as const) {
  test(`an answer that ${how} half way counts as no connection`, async ({ page, request }) => {
    test.slow(); // It waits as long as the worker does.
    const web = await webServer(request);
    try {
      await page.goto(web.url);
      await page.evaluate(() => navigator.serviceWorker.ready);
      await page.reload();
      await expect(page.getByRole("heading", { level: 1, name: "Resumen" })).toBeVisible();

      web.become(how);
      await page.getByRole("button", { name: "Presupuesto" }).click();

      await expect(page.getByRole("status").filter({ hasText: "Sin conexión" })).toBeVisible({
        timeout: 13_000,
      });
      await expect(page.locator('[aria-busy="true"]')).toHaveCount(0);
      await expect(page.getByText(/^No se (ha|han) podido/)).toHaveCount(0);
    } finally {
      await web.stop();
    }
  });
}
