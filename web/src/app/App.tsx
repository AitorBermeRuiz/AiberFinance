import "./tokens.css";
import "./shell.css";
import { InboxScreen } from "../screens/inbox/InboxScreen.tsx";

export function App() {
  return (
    <div className="shell">
      <header>
        <p className="kicker">AiberFinance</p>
      </header>
      <main>
        <InboxScreen />
      </main>
    </div>
  );
}
