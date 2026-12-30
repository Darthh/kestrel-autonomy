// On every page but the landing page: twenty minutes without an account, then a sign-in prompt over the
// page, which stays as it was. Someone signed in without a username is asked for one at once. And
// twenty minutes without any input lead back to the landing page, but not in the Windows app.
// The time is kept in the browser, so this asks people to sign in; it does not protect the files.
import { accountForm, accounts, onSignedIn, type Accounts } from "./account.ts";

const MINUTE = 60_000,
  TRIAL = 20 * MINUTE,
  IDLE = 20 * MINUTE,
  WARNING = MINUTE;
const USED = "kestrel.trial-used"; // ms, in all tabs and visits together
const here = (file: string) => new URL(file, import.meta.url).href; // this script lies in the site's root

let stirred = Date.now();
// A page inside the station (KestrelBeam, Ukraine Sim, Monte Carlo) only passes its input on.
let inside = false;
try {
  inside = window !== top && top!.origin === origin;
} catch {} // inside another site's page: on its own
if (!inside) void watch();
listen(inside ? () => top!.dispatchEvent(new Event("kestrel-input")) : () => (stirred = Date.now()));

function listen(stir: () => void) {
  for (const kind of ["pointerdown", "keydown", "wheel", "touchmove", "kestrel-input"]) addEventListener(kind, stir, { capture: true, passive: true });
  // Browsers also send moves when the page moves under a mouse that lies still.
  let at = "";
  addEventListener(
    "pointermove",
    ({ screenX, screenY }) => {
      const now = `${screenX} ${screenY}`;
      if (at && at !== now) stir();
      at = now;
    },
    { capture: true, passive: true },
  );
  // A gamepad sends no events.
  setInterval(() => {
    for (const pad of navigator.getGamepads?.() ?? []) if (pad?.buttons.some((b) => b.pressed) || pad?.axes.some((a) => Math.abs(a) > 0.25 && Math.abs(a) <= 1)) stir();
  }, 1000);
}

async function watch() {
  let state: Accounts | null = null,
    prompt: HTMLDialogElement | null = null,
    last = Date.now();
  const read = () => {
    try {
      return Number(localStorage.getItem(USED)) || 0;
    } catch {
      return 0;
    }
  };
  let used = read();
  const notice = document.createElement("p");
  notice.setAttribute("role", "status");
  notice.style.cssText =
    "position:fixed;left:50%;bottom:28px;translate:-50%;z-index:9999;margin:0;padding:14px 20px;background:#0b0b0c;color:#eaeaea;border:1px solid #ff6343;font:15px/1.4 Barlow,'Segoe UI',sans-serif";

  document.addEventListener("visibilitychange", () => (stirred = last = Date.now())); // coming back is a sign of life
  setInterval(() => {
    const now = Date.now(),
      passed = Math.min(now - last, 2000); // not the hours a laptop slept
    last = now;
    if (document.hidden) return;
    const idle = window.chrome?.webview ? 0 : now - stirred;
    if (idle >= IDLE) return location.assign(here("./"));
    if (idle >= IDLE - WARNING) {
      notice.textContent = `Still there? Going back to the home page in ${Math.ceil((IDLE - idle) / 1000)} s.`;
      (prompt ?? document.body).append(notice);
    } else notice.remove();
    if (!state || prompt || state.username) return;
    const settled = () => ((state!.email = state!.username = "signed in"), (prompt = null));
    if (state.email) return void (prompt = ask(state, settled));
    used = Math.max(used, read()) + passed;
    try {
      localStorage.setItem(USED, String(used));
    } catch {} // private browsing: this page counts on its own
    if (used >= TRIAL) prompt = ask(state, settled);
  }, 1000);

  const look = async () => (state = (await accounts()) ?? state);
  onSignedIn(look); // in another tab
  await look();
}

function ask(state: Accounts, signedIn: () => void) {
  const dialog = document.createElement("dialog"),
    style = document.createElement("link");
  let open = true;
  function finish() {
    if (!open) return;
    open = false;
    above.disconnect();
    dialog.remove();
    signedIn();
  }
  // A dialog of the page that opens later, as the hangar may while the page loads, would lie over the prompt
  // and take the cursor.
  let typing: HTMLElement | null = null;
  dialog.addEventListener("focusin", (e) => (typing = e.target as HTMLElement));
  const above = new MutationObserver((changes) => {
    if (!dialog.open || !changes.some(({ target }) => target !== dialog && (target as Element).matches("dialog:modal"))) return;
    const at = typing;
    dialog.close();
    dialog.showModal();
    at?.focus();
  });
  above.observe(document.body, { subtree: true, attributeFilter: ["open"] });
  dialog.className = "account-gate";
  dialog.setAttribute("aria-labelledby", "account-title");
  const form = document.createElement("div"),
    foot = document.createElement("footer");
  for (const [page, text] of [["./", "Back to the home page"], ["privacy-policy.html", "Privacy Policy"], ["terms-of-use.html", "Terms of Use"]]) {
    const link = document.createElement("a");
    link.href = here(page);
    link.textContent = text;
    if (page !== "./") link.target = "_blank"; // the page behind keeps its flight
    foot.append(link);
  }
  dialog.append(form, foot);
  accountForm(form, state, {
    about: "You’ve reached your free 20 minutes. Sign in or create a free account to keep going. This page stays as you left it.",
    popup: true,
    next: location.pathname + location.search + location.hash,
    done: finish,
  });
  // The page behind listens for keys to fly with.
  for (const kind of ["keydown", "keyup", "keypress"]) dialog.addEventListener(kind, (e) => e.stopPropagation());
  dialog.addEventListener("cancel", (e) => e.preventDefault());
  dialog.addEventListener("close", () => open && !dialog.open && dialog.showModal()); // a second Escape closes it all the same
  style.rel = "stylesheet";
  style.href = here("account.css");
  style.onload = style.onerror = () => open && dialog.showModal();
  document.head.append(style);
  document.body.append(dialog);
  return dialog;
}
