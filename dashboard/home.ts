import { accounts } from "./account.ts";
import "./film.ts";
import "./intro.ts";
import { hoverMenu } from "./live/motion.ts";

// Shown only where people can sign in: not on a mirror or a local copy.
void accounts().then((state) => {
  const link = document.getElementById("account")!;
  link.hidden = !state;
  if (state?.email) link.textContent = "Account";
});

const header = document.getElementById("header")!;
const menu = document.getElementById("menu")!;
const navigation = document.getElementById("navigation")!;
const simulators = document.getElementById("simulators")!;
const simulatorsButton = document.getElementById("simulatorsButton") as HTMLButtonElement;
const simulatorList = document.getElementById("simulatorList")!;
const narrow = matchMedia("(max-width: 1060px)");

function scrollHeader() {
  header.classList.toggle("solid", window.scrollY > 0);
}
scrollHeader();
window.addEventListener("scroll", scrollHeader, { passive: true });

function setSimulators(open: boolean) {
  simulatorList.hidden = !open;
  simulatorsButton.setAttribute("aria-expanded", String(open));
}
simulatorsButton.addEventListener("click", () => setSimulators(simulatorList.hidden as boolean));
// In the narrow menu the list pushes the links below it down, so there only a click opens or closes it.
hoverMenu(simulatorsButton, simulatorList, [simulators], () => !narrow.matches);
simulators.addEventListener("focusout", (event) => {
  if (!narrow.matches && event.relatedTarget && !simulators.contains(event.relatedTarget as Node)) setSimulators(false);
});

function setMenu(open: boolean) {
  setSimulators(false);
  menu.setAttribute("aria-expanded", String(open));
  header.classList.toggle("open", open);
}
menu.addEventListener("click", () => {
  const open = !header.classList.contains("open");
  setMenu(open);
  if (open) navigation.querySelector("a")!.focus({ preventScroll: true });
});
document.addEventListener("click", (event) => {
  if (!menu.contains(event.target as Node) && !simulatorsButton.contains(event.target as Node)) setMenu(false);
});
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && !simulatorList.hidden) {
    if (simulatorList.contains(document.activeElement)) simulatorsButton.focus();
    setSimulators(false);
  } else if (event.key === "Escape" && header.classList.contains("open")) {
    setMenu(false);
    menu.focus();
  }
});
header.addEventListener("focusout", (event) => {
  if (event.relatedTarget && !header.contains(event.relatedTarget as Node)) setMenu(false);
});
narrow.addEventListener("change", () => setMenu(false));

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
