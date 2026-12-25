// sign-in.html: the form, or for someone signed in, their account.
import { accountForm, accounts, signOut } from "./account.ts";
import "./film.ts";

const root = document.getElementById("account")!,
  query = new URLSearchParams(location.search);
// Where to go afterwards: only ever a page of this site, as a whole address (ownPage in worker/accounts.ts says why).
let next = new URL("live/", location.href).href;
try {
  const wanted = new URL(query.get("next") ?? next, location.href);
  if (wanted.origin === location.origin) next = wanted.href;
} catch {} // not an address

const state = await accounts();
if (state && !state.username) {
  accountForm(root, state, {
    heading: "h1",
    error: query.get("error") ? "Google sign-in did not finish. Please try again." : "",
    next,
    done: () => location.replace(next),
  });
} else {
  root.innerHTML = `<p class="account-label">[ Account ]</p><h1></h1><p class="account-about sign-in-as"></p><div class="account-row"><a class="account-submit">Continue to Kestrel</a></div>`;
  root.querySelector("h1")!.textContent = state ? "You’re signed in" : "Sign-in is unavailable";
  root.querySelector(".sign-in-as")!.textContent = state ? `${state.username} · ${state.email}` : "You can use Kestrel without an account for now.";
  root.querySelector<HTMLAnchorElement>(".account-submit")!.href = next;
  if (state) {
    const out = document.createElement("button");
    out.type = "button";
    out.className = "account-google";
    out.textContent = "Sign out";
    out.onclick = () => void signOut().then(() => location.reload(), (problem: Error) => (out.textContent = problem.message));
    root.querySelector(".account-row")!.append(out);
  }
}
