import { execFileSync } from "node:child_process";
import { expect, test } from "@playwright/test";
import { screenshot } from "./screenshot.ts";

// Today in Madrid, as the alert writes it ("16-12-26") and as the statement does ("16/12/2026").
const parts = Object.fromEntries(
  new Intl.DateTimeFormat("en-GB", {
    timeZone: "Europe/Madrid",
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
  })
    .formatToParts(new Date())
    .map((part) => [part.type, part.value]),
);
const isoDay = `${parts.year}-${parts.month}-${parts.day}`;
const alertDay = `${parts.day}-${parts.month}-${parts.year?.slice(2)}`;
const statementDay = `${parts.day}/${parts.month}/${parts.year}`;

test("a CaixaBank statement is uploaded and its line joins the transfer its alert email brought", async ({
  page,
  request,
}, testInfo) => {
  // Both screen sizes share one store: each transfers its own memo and amount.
  const size = testInfo.project.name;
  const memo = `ahorro ${size}`;
  const [shown, typed] = size === "iphone" ? ["31,41", "-31.41"] : ["27,18", "-27.18"];
  const alert = await request.post("/api/capture/notices", {
    data: {
      source: "caixabank",
      raw_text:
        "<html><head><title>CaixaBank</title></head><body><p>CaixaBank te informa</p>" +
        `<p>Aviso de transferencia</p><p>El ${alertDay} se ha realizado un CARGO de ${memo} en la cuenta acabada en 987 por un importe de ${shown} EUR realizada por ANA LOPEZ GARCIA.` +
        "</p><p>Recuerda que puedes gestionar tus cuentas desde la app.</p></body></html>",
    },
    headers: { "X-Api-Token": process.env.AIBERFINANCE_E2E_CAPTURE_TOKEN ?? "" },
  });
  expect(await alert.json()).toMatchObject({ status: "created" });

  // A binary Excel cannot be written here: the service's test helper makes it.
  const file = execFileSync(
    "uv",
    [
      "run",
      "--locked",
      "--directory",
      "../service",
      "python",
      "tests/caixabank_files.py",
      isoDay,
      memo,
      "Aitor OpenBank",
      typed,
      "1234.56",
    ],
    { maxBuffer: 1 << 20 },
  );

  await page.goto("/");
  await page
    .getByRole("navigation", { name: "Pantallas" })
    .getByRole("button", { name: "Subir extracto" })
    .click();
  await page.getByLabel("Ficheros del banco").setInputFiles({
    name: `caixa-${size}.xls`,
    mimeType: "application/vnd.ms-excel",
    buffer: file,
  });

  const answered = page.getByRole("list", { name: "Subidos ahora" }).getByRole("listitem");
  await expect(answered.filter({ hasText: `caixa-${size}.xls` })).toContainText(
    `Subido caixa-${size}.xls a CaixaBank: 1 línea leída, 1 juntada y 0 movimientos nuevos.`,
  );
  const uploaded = page.getByRole("list", { name: "Extractos subidos" }).getByRole("listitem");
  await expect(uploaded.filter({ hasText: `caixa-${size}.xls` })).toContainText(
    `hasta el ${statementDay}`,
  );
  // No long number of the file is shown.
  await expect(page.getByRole("main")).not.toContainText("ES00");
  await page.screenshot({
    path: screenshot(testInfo, "upload-caixabank-statement"),
    fullPage: true,
  });
});
