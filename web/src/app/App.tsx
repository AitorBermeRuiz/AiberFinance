import "./tokens.css";
import "./shell.css";
import { useState } from "react";
import { BudgetScreen } from "../screens/budget/BudgetScreen.tsx";
import { InboxScreen } from "../screens/inbox/InboxScreen.tsx";
import { NewMovementScreen } from "../screens/new-movement/NewMovementScreen.tsx";
import { ReconciliationScreen } from "../screens/reconciliation/ReconciliationScreen.tsx";
import { RulesScreen } from "../screens/rules/RulesScreen.tsx";
import { UploadStatementScreen } from "../screens/upload-statement/UploadStatementScreen.tsx";

// Each screen's button: its text, and a name for screen readers when the text is a sign.
const screens = {
  inbox: { text: "Bandeja", label: undefined, show: InboxScreen },
  budget: { text: "Presupuesto", label: undefined, show: BudgetScreen },
  rules: { text: "Reglas", label: undefined, show: RulesScreen },
  uploadStatement: { text: "Subir extracto", label: undefined, show: UploadStatementScreen },
  reconciliation: { text: "Cuadre", label: undefined, show: ReconciliationScreen },
  newMovement: { text: "+", label: "Apuntar un movimiento", show: NewMovementScreen },
} as const;
type Screen = keyof typeof screens;

export function App() {
  const [screen, setScreen] = useState<Screen>("inbox");
  const Shown = screens[screen].show;
  return (
    <div className="shell">
      <header>
        <p className="kicker">AiberFinance</p>
        <nav aria-label="Pantallas">
          {(Object.keys(screens) as Screen[]).map((name) => (
            <button
              key={name}
              type="button"
              aria-label={screens[name].label}
              aria-current={screen === name ? "page" : undefined}
              onClick={() => setScreen(name)}
            >
              {screens[name].text}
            </button>
          ))}
        </nav>
      </header>
      <main>
        <Shown />
      </main>
    </div>
  );
}
