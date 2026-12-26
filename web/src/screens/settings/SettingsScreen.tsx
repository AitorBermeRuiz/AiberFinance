import "./settings.css";
import { AccountsScreen } from "../accounts/AccountsScreen.tsx";
import { CategoriesScreen } from "../categories/CategoriesScreen.tsx";
import { RecurringScreen } from "../recurring/RecurringScreen.tsx";
import { RemindersScreen } from "../reminders/RemindersScreen.tsx";
import { RulesScreen } from "../rules/RulesScreen.tsx";

// The screens used now and then, each in a tab; every tab stays in its place, the chosen one pressed.
const tabs = {
  categories: { text: "Categorías", show: CategoriesScreen },
  recurring: { text: "Recurrentes", show: RecurringScreen },
  rules: { text: "Reglas", show: RulesScreen },
  accounts: { text: "Cuentas y tarjetas", show: AccountsScreen },
  reminders: { text: "Recordatorios", show: RemindersScreen },
} as const;
export type SettingsTab = keyof typeof tabs;

export function SettingsScreen({
  tab,
  onTab,
}: {
  tab: SettingsTab;
  onTab: (tab: SettingsTab) => void;
}) {
  const Shown = tabs[tab].show;
  return (
    <>
      <fieldset className="views settings-tabs" aria-label="Ajustes">
        {(Object.keys(tabs) as SettingsTab[]).map((name) => (
          <button key={name} type="button" aria-pressed={tab === name} onClick={() => onTab(name)}>
            {tabs[name].text}
          </button>
        ))}
      </fieldset>
      <Shown />
    </>
  );
}
