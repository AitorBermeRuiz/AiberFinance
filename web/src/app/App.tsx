import "./tokens.css";
import "./shell.css";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { isOffline, useReturn } from "../api/connection.ts";
import type { components } from "../api/schema.ts";
import { BEHIND_MS, type Read, reader, useSending, useUploading } from "../api/service.ts";
import { keepAgain } from "../offline/register.ts";
import { AnnualScreen } from "../screens/annual/AnnualScreen.tsx";
import { BudgetScreen } from "../screens/budget/BudgetScreen.tsx";
import { Descriptions } from "../screens/categories/CategoryName.tsx";
import { InboxScreen } from "../screens/inbox/InboxScreen.tsx";
import { MovementsScreen } from "../screens/movements/MovementsScreen.tsx";
import { NewMovementScreen } from "../screens/new-movement/NewMovementScreen.tsx";
import { PisoScreen } from "../screens/piso/PisoScreen.tsx";
import { ReconciliationScreen } from "../screens/reconciliation/ReconciliationScreen.tsx";
import { SettingsScreen, type SettingsTab } from "../screens/settings/SettingsScreen.tsx";
import { SummaryScreen } from "../screens/summary/SummaryScreen.tsx";
import {
  NO_UPLOAD,
  UploadStatementScreen,
} from "../screens/upload-statement/UploadStatementScreen.tsx";
import { FootNotice } from "./FootNotice.tsx";
import { openedByReminder, useBadge, useComeBack, useReminderTaps } from "./reminders.ts";

// Each screen in the navigation: its name and its icon's path.
const screens = {
  summary: {
    text: "Resumen",
    icon: "M3 11l9-8 9 8 M5 10v10h14V10 M10 20v-6h4v6",
    // Its `show` is drawn below, which hands it the ways to the other screens.
  },
  annual: {
    text: "Resumen anual",
    icon: "M4 20V10 M10 20V4 M16 20v-7 M3 20h18",
    show: AnnualScreen,
  },
  inbox: {
    text: "Bandeja",
    icon: "M4 5h16v14H4z M4 13h5l2 3h2l2-3h5",
    // Its `show` is drawn below, which hands it the inbox.
  },
  movements: {
    text: "Movimientos",
    icon: "M4 6h16 M4 12h16 M4 18h10",
    // Its `show` is drawn below, which hands it the category to open on.
  },
  budget: {
    text: "Presupuesto",
    icon: "M5 19V9 M12 19V4 M19 19v-7",
    // Its `show` is drawn below, which hands it the way to the Resumen anual.
  },
  piso: {
    text: "Piso",
    icon: "M3 11l9-8 9 8 M6 9.5V20h12V9.5 M10 20v-5h4v5",
    show: PisoScreen,
  },
  reconciliation: {
    text: "Cuadre",
    icon: "M5 5h14v14H5z M8 12l3 3 5-6",
    show: ReconciliationScreen,
  },
  uploadStatement: {
    text: "Subir extracto",
    icon: "M12 16V4 M8 8l4-4 4 4 M4 14v6h16v-6",
    // Its `show` is drawn below, which hands it the last upload.
  },
} as const;
type Screen = keyof typeof screens | "newMovement" | "settings";

/** Brings the open screen's button to the middle of the phone's bar, which scrolls sideways. */
function center(button: HTMLButtonElement | null) {
  const bar = button?.parentElement;
  if (bar) bar.scrollLeft = button.offsetLeft - (bar.clientWidth - button.offsetWidth) / 2;
}

/** Where the Summary may send the owner: a month, in the Cuadre or in Movimientos, and there a
 * category too. Empty, a screen opens as its own button does. */
const NOWHERE = { month: "", category: "" };

export function App() {
  const [screen, setScreen] = useState<Screen>(() => openedByReminder()?.screen ?? "summary");
  const [sentTo, setSentTo] = useState(NOWHERE);
  // The month the Presupuesto opens on when a reminder leads to it; "" starts at the service's. Each
  // tap is counted: with the Presupuesto open on another month, it opens again.
  const [budgetStart, setBudgetStart] = useState(() => ({
    month: openedByReminder()?.month ?? "",
    taps: 0,
  }));
  // Ajustes opens again on the tab it was left on, for as long as the app stays open.
  const [settingsTab, setSettingsTab] = useState<SettingsTab>("categories");
  // What became of the last upload, which may end while the owner is on another screen.
  const [lastUpload, setLastUpload] = useState(NO_UPLOAD);
  const uploading = useUploading();
  // How many times a screen has been asked for, also the one already open.
  const [opened, setOpened] = useState(0);
  // The Summary is drawn in place below: a component made here would be a new one on every
  // render, and the inbox count's read would remount it.
  const Shown =
    screen === "newMovement"
      ? NewMovementScreen
      : screen === "summary" ||
          screen === "inbox" ||
          screen === "movements" ||
          screen === "budget" ||
          screen === "uploadStatement" ||
          screen === "settings"
        ? null
        : screens[screen].show;
  // The inbox, read once for every place that shows its number: beside «Bandeja», the Bandeja
  // itself and the Resumen, so they never disagree. Read again after every change made on any
  // screen and on every move to another screen, so a notice that arrived meanwhile shows.
  const [inbox, setInbox] = useState<Read<components["schemas"]["Inbox"]>>({ state: "reading" });
  // Why the last read failed, or empty. What was read before it stays, with any form open in the
  // Bandeja, which says the failure beside it and sends no change from its rows until it is read.
  // Its number is shown nowhere meanwhile.
  const [inboxProblem, setInboxProblem] = useState("");
  const readInbox = useMemo(
    () =>
      reader("/api/inbox", "No se ha podido leer la Bandeja.", (read) => {
        const failed = read.state === "failed";
        setInboxProblem(failed ? read.why : "");
        setInbox((held) => (failed && held.state === "read" ? held : read));
      }),
    [],
  );
  // Tried again until it is read: the Bandeja is held meanwhile. Offline, the return reads it.
  useEffect(() => {
    if (inboxProblem === "") return;
    let next: ReturnType<typeof setTimeout>;
    let stopped = false;
    const wait = () => {
      next = setTimeout(async () => {
        if (!isOffline()) await readInbox({ fresh: true });
        if (!stopped) wait();
      }, BEHIND_MS);
    };
    wait();
    return () => {
      stopped = true;
      clearTimeout(next);
    };
  }, [inboxProblem, readInbox]);
  // Read again when what is held may be of before a change, or of long ago: until it answers, the
  // Bandeja sends nothing from its rows, which could say another thing than the service has.
  const [refreshing, setRefreshing] = useState(false);
  const refreshInbox = useCallback(
    async (options?: { fresh: boolean }) => {
      setRefreshing(true);
      await readInbox(options);
      setRefreshing(false);
    },
    [readInbox],
  );
  // Whether the Bandeja has already waited for its own change to be read.
  const readItsChange = useRef(false);
  const readChange = useCallback(() => {
    readItsChange.current = true;
    return readInbox();
  }, [readInbox]);
  // What each category's name shows on demand, read again after every change too.
  const [categories, setCategories] = useState<Read<components["schemas"]["Categories"]>>({
    state: "reading",
  });
  const readCategories = useMemo(
    () => reader("/api/categories", "No se han podido leer las categorías.", setCategories),
    [],
  );
  const descriptions = useMemo(
    () =>
      new Map(
        categories.state === "read"
          ? categories.data.categories.map((c) => [c.name, c.description])
          : [],
      ),
    [categories],
  );
  const busy = useSending();
  useEffect(() => {
    if (!busy) {
      if (!readItsChange.current) void refreshInbox();
      readItsChange.current = false;
      void readCategories();
      keepAgain();
    }
  }, [busy, refreshInbox, readCategories]);
  useReturn(() => {
    // Failed, it keeps the rows by itself, held until a retry is answered.
    void refreshInbox({ fresh: true });
    void readCategories({ keepShown: true });
    keepAgain();
  });
  // Null while it is not known.
  const known = inbox.state === "read" && inboxProblem === "" ? inbox.data : null;
  const pending = known?.count ?? null;
  const open = (next: Screen, sent = NOWHERE) => {
    // Seen and left behind. One still under way is kept for when the owner comes back.
    if (screen === "uploadStatement" && next !== screen && !uploading) setLastUpload(NO_UPLOAD);
    setOpened((times) => times + 1);
    setScreen(next);
    setSentTo(sent);
    window.scrollTo(0, 0); // It may be opened from far down another one.
    if (next !== "budget") setBudgetStart(({ taps }) => ({ month: "", taps }));
    // A change on its way ends by reading it: another read here would only make it end later. An
    // upload may take minutes, too long to show what there was before it.
    if (!busy || uploading) void refreshInbox();
  };
  useReminderTaps(({ screen: reminded, month }) => {
    open(reminded);
    if (month !== "") setBudgetStart(({ taps }) => ({ month, taps: taps + 1 }));
  });
  useBadge(known);
  // The number may be another by now. Offline, the return reads it.
  useComeBack(() => {
    if (!isOffline()) void refreshInbox({ fresh: true });
  });
  return (
    <div className="app">
      <header className="sidebar">
        <p className="brand">
          <img className="brandmark" src="/logo.svg" alt="" />
          <span>
            aiber<span>finance</span>
          </span>
        </p>
        <p className="nav-label">Mi espacio</p>
        <nav aria-label="Pantallas">
          {(Object.keys(screens) as (keyof typeof screens)[]).map((name) => (
            <button
              key={name}
              ref={screen === name ? center : undefined}
              type="button"
              aria-current={screen === name ? "page" : undefined}
              onClick={() => open(name)}
            >
              <svg viewBox="0 0 24 24" aria-hidden="true">
                <path d={screens[name].icon} />
              </svg>
              <span>{screens[name].text}</span>
              {name === "inbox" && pending !== null && pending > 0 && (
                <b className="nav-count">{pending}</b>
              )}
            </button>
          ))}
          <button
            type="button"
            className="add"
            aria-label="Apuntar un movimiento"
            aria-current={screen === "newMovement" ? "page" : undefined}
            onClick={() => open("newMovement")}
          >
            + <span>Apuntar movimiento</span>
          </button>
          <button
            ref={screen === "settings" ? center : undefined}
            type="button"
            className="settings"
            aria-current={screen === "settings" ? "page" : undefined}
            onClick={() => open("settings")}
          >
            <svg viewBox="0 0 24 24" aria-hidden="true">
              <path d="M12 9a3 3 0 1 0 0 6a3 3 0 1 0 0-6 M12 5a7 7 0 1 0 0 14a7 7 0 1 0 0-14 M12 2v3 M12 19v3 M2 12h3 M19 12h3 M4.9 4.9l2.1 2.1 M17 17l2.1 2.1 M4.9 19.1l2.1-2.1 M17 7l2.1-2.1" />
            </svg>
            <span>Ajustes</span>
          </button>
        </nav>
      </header>
      <div className="screen">
        <main>
          <Descriptions value={descriptions}>
            {screen === "inbox" ? (
              <InboxScreen
                inbox={inbox}
                problem={inboxProblem}
                refreshing={refreshing}
                readInbox={readChange}
              />
            ) : screen === "movements" ? (
              <MovementsScreen initialMonth={sentTo.month} initialCategory={sentTo.category} />
            ) : screen === "budget" ? (
              <BudgetScreen
                key={budgetStart.taps}
                initialMonth={budgetStart.month}
                onOpenYear={() => open("annual")}
              />
            ) : screen === "uploadStatement" ? (
              <UploadStatementScreen last={lastUpload} setLast={setLastUpload} opened={opened} />
            ) : screen === "settings" ? (
              <SettingsScreen tab={settingsTab} onTab={setSettingsTab} />
            ) : Shown === null ? (
              <SummaryScreen
                pending={pending}
                onOpenInbox={() => open("inbox")}
                onOpenMovements={(month, category) => open("movements", { month, category })}
                onOpenReconciliation={(month) => open("reconciliation", { ...NOWHERE, month })}
              />
            ) : screen === "reconciliation" ? (
              <ReconciliationScreen initialMonth={sentTo.month} />
            ) : (
              <Shown />
            )}
          </Descriptions>
        </main>
        <FootNotice uploadToSee={screen !== "uploadStatement" && lastUpload !== NO_UPLOAD} />
      </div>
    </div>
  );
}
