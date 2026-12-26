// The sign-in form, shared by sign-in.html and the prompt of gate.ts. worker/accounts.ts answers it.
import { PASSWORD_MAX, passwordStrength } from "./password-rules.ts";
import { USERNAME_MAX, usernameError } from "./username-rules.ts";

export interface Accounts {
  /** Who is signed in. */
  email: string | null;
  /** Null for someone signed in who has still to choose one. */
  username: string | null;
  /** Whether Google sign-in and emailed codes are set up. */
  google: boolean;
  codes: boolean;
}
type Mode = "sign-in" | "sign-up" | "reset" | "verify" | "username";

const channel = () => new BroadcastChannel("kestrel-account");

/** Null where there are no accounts: a mirror, a local copy, or offline. */
export async function accounts(): Promise<Accounts | null> {
  try {
    const found = (await (await fetch("/api/auth/session")).json()) as Accounts;
    return typeof found.google === "boolean" ? found : null;
  } catch {
    return null;
  }
}

async function send(path: string, body: object) {
  const reply = await fetch("/api/auth/" + path, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body) }).catch(() => null);
  const answer = (await reply?.json().catch(() => null)) as { error?: string; challenge?: string; email?: string; username?: string | null } | null;
  if (!reply?.ok) throw new Error(answer?.error ?? "Could not reach the server. Check your connection and try again.");
  return answer ?? {};
}

export const signOut = () => send("sign-out", {});
/** Calls back when any tab, or Google's window, has signed in. */
export function onSignedIn(then: () => void) {
  channel().onmessage = (message) => message.data === "signed-in" && then();
}

const words: Record<Mode, { title: string; about: string; submit: string; ask: string; other: string; to: Mode }> = {
  "sign-in": { title: "Sign in", about: "Welcome back.", submit: "Sign in", ask: "New to Kestrel?", other: "Create an account", to: "sign-up" },
  "sign-up": { title: "Create your account", about: "It’s free. We’ll email you a code to confirm your address.", submit: "Create account", ask: "Already have an account?", other: "Sign in", to: "sign-in" },
  reset: { title: "Set a new password", about: "We’ll email you a code to confirm it’s you.", submit: "Send code", ask: "Remembered it?", other: "Sign in", to: "sign-in" },
  username: { title: "Choose a username", about: "Other people see it over your drone and beside your race times in KestrelBeam. Your email stays private.", submit: "Save username", ask: "", other: "", to: "username" },
  verify: { title: "Check your email", about: "", submit: "Verify email", ask: "No code? Check your spam folder.", other: "Start over", to: "sign-up" },
};

export interface FormOptions {
  heading?: "h1" | "h2";
  /** Shown above the form in place of its own first line. */
  about?: string;
  error?: string;
  /** Google opens in a small window, so the page behind keeps its flight. */
  popup?: boolean;
  /** The page to come to from Google otherwise. */
  next?: string;
  done(): void;
}

export function accountForm(root: HTMLElement, ways: Accounts, { heading = "h2", about, error, popup, next = "/", done }: FormOptions) {
  root.classList.add("account");
  root.innerHTML = `
    <p class="account-label">[ Account ]</p>
    <${heading} id="account-title"></${heading}>
    <p class="account-about"></p>
    <button type="button" class="account-google">
      <svg width="18" height="18" viewBox="0 0 18 18" aria-hidden="true">
        <path fill="#4285F4" d="M17.64 9.2c0-.64-.06-1.25-.16-1.84H9v3.48h4.84a4.14 4.14 0 0 1-1.8 2.72v2.26h2.9c1.7-1.57 2.7-3.88 2.7-6.62Z"/>
        <path fill="#34A853" d="M9 18c2.43 0 4.47-.8 5.96-2.18l-2.9-2.26c-.8.54-1.84.86-3.06.86-2.35 0-4.34-1.59-5.05-3.72H.96v2.33A9 9 0 0 0 9 18Z"/>
        <path fill="#FBBC05" d="M3.95 10.7A5.4 5.4 0 0 1 3.67 9c0-.59.1-1.16.28-1.7V4.96H.96A9 9 0 0 0 0 9c0 1.45.35 2.83.96 4.04l2.99-2.34Z"/>
        <path fill="#EA4335" d="M9 3.58c1.32 0 2.51.46 3.44 1.35l2.58-2.58C13.46.89 11.43 0 9 0A9 9 0 0 0 .96 4.96l2.99 2.34C4.66 5.17 6.65 3.58 9 3.58Z"/>
      </svg>
      Continue with Google
    </button>
    <p class="account-or">or</p>
    <form>
      <label class="account-name">Username<input name="username" autocomplete="username" autocapitalize="none" spellcheck="false" maxlength="${USERNAME_MAX}" required aria-describedby="account-name-help">
        <small id="account-name-help">3 to ${USERNAME_MAX} letters, numbers or underscores. Other people can see it.</small>
      </label>
      <label class="account-details"><span></span><input name="email" autocapitalize="none" spellcheck="false" maxlength="254" required></label>
      <label class="account-details">Password<input name="password" type="password" maxlength="${PASSWORD_MAX}" required></label>
      <div class="account-strength">
        <div class="account-bars" aria-hidden="true"><i></i><i></i><i></i><i></i></div>
        <p><span id="account-rules">At least 8 characters, with a number and a symbol.</span><b aria-live="polite"></b></p>
      </div>
      <button type="button" class="account-forgot">Forgot your password?</button>
      <label class="account-code">Six-digit code
        <input name="code" inputmode="numeric" autocomplete="one-time-code" pattern="[0-9]{6}" maxlength="6" placeholder="000000" required aria-describedby="account-code-help">
        <small id="account-code-help">The code expires in 10 minutes.</small>
      </label>
      <p class="account-error" role="alert"></p>
      <button class="account-submit"></button>
    </form>
    <p class="account-switch"><span></span> <button type="button"></button></p>`;
  const $ = <E extends HTMLElement = HTMLElement>(selector: string) => root.querySelector<E>(selector)!;
  const form = $<HTMLFormElement>("form"),
    [username, email, password, code] = ["username", "email", "password", "code"].map((name) => form.elements.namedItem(name) as HTMLInputElement),
    submit = $<HTMLButtonElement>(".account-submit"),
    meter = $(".account-strength"),
    say = (text: string) => ($(".account-error").textContent = text);
  let mode: Mode = "sign-in",
    challenge = "";

  function show(to: Mode, message = "") {
    mode = to;
    const w = words[mode],
      choosing = mode === "sign-up" || mode === "reset",
      verifying = mode === "verify",
      naming = mode === "username";
    $("#account-title").textContent = w.title;
    $(".account-about").textContent = verifying ? `Enter the code we sent to ${email.value}.` : ((!naming && about) || (mode === "sign-up" && !ways.codes ? "It’s free." : w.about));
    submit.textContent = w.submit;
    $(".account-switch span").textContent = w.ask;
    $(".account-switch button").textContent = w.other;
    const only = (hidden: boolean, ...elements: Iterable<HTMLElement>[]) => {
      for (const group of elements) for (const e of group) e.hidden = hidden;
    };
    only(verifying || naming || !ways.google, [$(".account-google"), $(".account-or")]);
    only(verifying || naming, root.querySelectorAll<HTMLElement>(".account-details"));
    only(!verifying, [$(".account-code")]);
    only(!choosing, [meter]);
    only(mode !== "sign-up" && !naming, [$(".account-name")]);
    only(naming, [$(".account-switch")]);
    only(mode !== "sign-in" || !ways.codes, [$(".account-forgot")]);
    // A hidden field must not hold up the form.
    email.disabled = password.disabled = verifying || naming;
    username.disabled = mode !== "sign-up" && !naming;
    $(".account-details span").textContent = mode === "sign-in" ? "Username or email" : "Email";
    email.type = mode === "sign-in" ? "text" : "email";
    email.autocomplete = mode === "sign-in" ? "username" : "email";
    code.disabled = !verifying;
    password.autocomplete = choosing ? "new-password" : "current-password";
    if (choosing) password.setAttribute("aria-describedby", "account-rules");
    else password.removeAttribute("aria-describedby");
    code.value = "";
    say(message);
    if (verifying) code.focus();
    if (naming) username.focus();
  }

  function measure() {
    const { score, ok, label } = passwordStrength(password.value);
    meter.dataset.score = String(score);
    meter.dataset.ok = String(ok);
    $(".account-strength b").textContent = label;
  }
  form.addEventListener("input", () => say("")); // the last answer was about something else
  password.addEventListener("input", measure);
  code.addEventListener("input", () => {
    code.value = code.value.replace(/\D/g, "");
    if (code.value.length === 6) form.requestSubmit();
  });
  $(".account-switch button").addEventListener("click", () => show(words[mode].to));
  $(".account-forgot").addEventListener("click", () => {
    password.value = "";
    measure();
    show("reset");
  });
  $(".account-google").addEventListener("click", () => {
    const place = [screenX + (outerWidth - 480) / 2, screenY + (outerHeight - 640) / 2].map(Math.round);
    if (popup && open("/api/auth/google?popup=1", "kestrel-google", `width=480,height=640,left=${place[0]},top=${place[1]}`)) return;
    location.href = "/api/auth/google?next=" + encodeURIComponent(next);
  });

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (submit.disabled) return;
    if ((mode === "sign-up" || mode === "reset") && !passwordStrength(password.value).ok) {
      say("Use a password with at least 8 characters, a number and a symbol.");
      password.focus();
      return;
    }
    const wrong = username.disabled ? null : usernameError(username.value);
    if (wrong) {
      say(wrong);
      username.focus();
      return;
    }
    say("");
    submit.disabled = true;
    submit.textContent = "Please wait…";
    try {
      const answer = await (mode === "verify"
        ? send("verify", { challenge, code: code.value })
        : mode === "username"
          ? send("username", { username: username.value })
          : send(mode === "sign-in" ? "sign-in" : "register", {
              email: email.value,
              password: password.value,
              ...(mode === "sign-up" && { username: username.value }),
            }));
      if (answer.challenge) {
        challenge = answer.challenge;
        email.value = answer.email!;
        show("verify");
        return;
      }
      if (!answer.username) return show("username");
      channel().postMessage("signed-in");
      done();
    } catch (problem) {
      show(mode, (problem as Error).message);
    } finally {
      submit.disabled = false;
      submit.textContent = words[mode].submit;
    }
  });
  // Google's window, or another tab.
  onSignedIn(async () => {
    const state = await accounts();
    if (state?.email && !state.username) show("username");
    else if (state?.email) done();
  });
  measure();
  show(ways.email ? "username" : "sign-in", error);
}
