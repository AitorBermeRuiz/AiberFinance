import "./tokens.css";
import "./shell.css";
import { useState } from "react";
import { BudgetScreen } from "../screens/budget/BudgetScreen.tsx";
import { InboxScreen } from "../screens/inbox/InboxScreen.tsx";

const screens = { inbox: "Bandeja", budget: "Presupuesto" } as const;
type Screen = keyof typeof screens;

export function App() {
  const [screen, setScreen] = useState<Screen>("inbox");
  return (
    <div className="shell">
      <header>
        <p className="kicker">AiberFinance</p>
        <nav aria-label="Pantallas">
          {(Object.keys(screens) as Screen[]).map((name) => (
            <button
              key={name}
              type="button"
              aria-current={screen === name ? "page" : undefined}
              onClick={() => setScreen(name)}
            >
              {screens[name]}
            </button>
          ))}
        </nav>
      </header>
      <main>{screen === "inbox" ? <InboxScreen /> : <BudgetScreen />}</main>
    </div>
  );
}
