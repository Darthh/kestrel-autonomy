// Motion borrowed from LunaTerminal's Finance tabs and menus: the current workspace's underline
// slides between tabs, and dropdowns open on hover as well as on click (their spring entrance is
// in station.css).

// One bar under the current tab, on the bottom edge of `header`, moved with transform and width
// so a quick run of picks reverses smoothly. The first placement jumps there, so the page does not
// open with a slide from the left.
export function slidingUnderline(nav, header) {
  const pill = document.createElement("span");
  pill.className = "nav-pill";
  pill.setAttribute("aria-hidden", "true");
  nav.prepend(pill);
  const place = () => {
    const tab = nav.querySelector("[aria-current]");
    if (!tab?.offsetWidth) return nav.classList.remove("has-pill");
    const first = !nav.classList.contains("has-pill");
    if (first) pill.style.transition = "none";
    pill.style.setProperty("--pill-x", tab.offsetLeft + "px");
    pill.style.setProperty("--pill-y", header.getBoundingClientRect().bottom - nav.getBoundingClientRect().top - 2 + "px");
    pill.style.width = tab.offsetWidth + "px";
    nav.classList.add("has-pill");
    if (first) {
      pill.getBoundingClientRect();
      pill.style.transition = "";
    }
  };
  new ResizeObserver(place).observe(nav);
  document.fonts?.ready.then(place);
  place();
  return place;
}

// Hovering any of `zones` opens `menu` through its own button (so its state and aria stay as the
// click sets them); leaving them all closes it after a short grace to cross the gap. A click
// right after a hover-open keeps the menu open instead of toggling it shut. Mouse only: touch
// and keyboard keep the click.
export function hoverMenu(button, menu, zones) {
  let timer = 0,
    opened = 0;
  const set = (open) => {
    if (menu.hidden !== open) return;
    if (!open) opened = 0; // the guard below is for the user's click, not this one
    button.click();
    if (open) opened = performance.now();
  };
  button.addEventListener(
    "click",
    (event) => {
      if (!menu.hidden && performance.now() - opened < 500) event.stopImmediatePropagation();
    },
    true
  );
  for (const zone of zones) {
    zone.addEventListener("pointerenter", (event) => {
      if (event.pointerType !== "mouse" || button.disabled) return;
      clearTimeout(timer);
      set(true);
    });
    zone.addEventListener("pointerleave", (event) => {
      if (event.pointerType !== "mouse") return;
      clearTimeout(timer);
      timer = setTimeout(() => set(false), 220);
    });
  }
}
