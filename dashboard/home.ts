import { accounts } from "./account.ts";
import "./film.ts";
import "./intro.ts";

// Shown only where people can sign in: not on a mirror or a local copy.
void accounts().then((state) => {
  const link = document.getElementById("account")!;
  link.hidden = !state;
  if (state?.email) link.textContent = "Account";
});

const header = document.getElementById("header")!;
const menu = document.getElementById("menu")!;
const navigation = document.getElementById("navigation")!;

function scrollHeader() {
  header.classList.toggle("solid", window.scrollY > 0);
}
scrollHeader();
window.addEventListener("scroll", scrollHeader, { passive: true });

function setMenu(open: boolean) {
  menu.setAttribute("aria-expanded", String(open));
  header.classList.toggle("open", open);
}
menu.addEventListener("click", () => {
  const open = !header.classList.contains("open");
  setMenu(open);
  if (open) navigation.querySelector("a")!.focus({ preventScroll: true });
});
document.addEventListener("click", (event) => {
  if (!menu.contains(event.target as Node)) setMenu(false);
});
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && header.classList.contains("open")) {
    setMenu(false);
    menu.focus();
  }
});
header.addEventListener("focusout", (event) => {
  if (event.relatedTarget && !header.contains(event.relatedTarget as Node)) setMenu(false);
});
matchMedia("(max-width: 1060px)").addEventListener("change", () => setMenu(false));

// The links remain visible without JavaScript. Only narrow layouts need disclosure buttons.
const compactFooter = matchMedia("(max-width: 850px)");
for (const heading of document.querySelectorAll(".footer-group h2")) {
  const title = heading.textContent;
  const links = heading.nextElementSibling as HTMLElement;
  const button = document.createElement("button");
  button.type = "button";
  button.textContent = title;
  button.setAttribute("aria-controls", links.id);
  function expand(open: boolean) {
    links.hidden = !open;
    button.setAttribute("aria-expanded", String(open));
  }
  function layoutGroup() {
    heading.replaceChildren(compactFooter.matches ? button : title);
    expand(!compactFooter.matches || links.contains(document.activeElement));
  }
  button.addEventListener("click", () => expand(links.hidden as boolean));
  compactFooter.addEventListener("change", layoutGroup);
  layoutGroup();
}
