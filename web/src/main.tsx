import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { watchConnection } from "./api/connection.ts";
import { App } from "./app/App.tsx";
import { installOffline } from "./offline/register.ts";

watchConnection();
installOffline();

// biome-ignore lint/style/noNonNullAssertion: index.html always carries #root.
createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
