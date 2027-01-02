// Motion borrowed from LunaTerminal's Finance tabs and menus: the current workspace's underline
// slides between tabs, and dropdowns open on hover as well as on click (their spring entrance is
// in identity.css).

// One bar under the current tab, on the bottom edge of `header`, moved with transform and width
// so a quick run of picks reverses smoothly. The first placement jumps there, so the page does not
// open with a slide from the left.
/** Watches for a button or a row of a list being held down, and says whether one is. Redrawing a list replaces what
 *  is held, and the browser then reports no click. Forgets a press after a second, as its release may never come. */
export function pressWatch(page: EventTarget = window, now = () => performance.now()): () => boolean {
  let since = -Infinity;
  page.addEventListener("pointerdown", (e) => {
    if ((e.target as Element).closest("button,summary,li,a")) since = now();
  }, true);
  for (const end of ["pointerup", "pointercancel"]) page.addEventListener(end, () => (since = -Infinity), true);
  return () => now() - since < 1000;
}

/** Says whether what a picture is made of differs from the last time, so that a still one is not drawn again. */
export function changes() {
  let last: unknown[] = [];
  return (...now: unknown[]) => {
    const same = now.length === last.length && now.every((v, i) => v === last[i]);
    last = now;
    return !same;
  };
}

/** Replace what is in `root`, and give the keyboard's focus back to the same row or button: the one with the same
 *  data attributes. */
export function refill(root: HTMLElement, content: string | Node[]) {
  const at = root.contains(document.activeElement) ? JSON.stringify((document.activeElement as HTMLElement).dataset) : "{}";
  if (typeof content === "string") root.innerHTML = content;
  else root.replaceChildren(...content);
  if (at !== "{}") [...root.querySelectorAll<HTMLElement>("*")].find((e) => JSON.stringify(e.dataset) === at)?.focus({ preventScroll: true });
}

export function slidingUnderline(nav: HTMLElement, header: HTMLElement): () => void {
  const pill = document.createElement("span");
  pill.className = "nav-pill";
  pill.setAttribute("aria-hidden", "true");
  nav.prepend(pill);
  const place = () => {
    const tab = nav.querySelector<HTMLElement>("[aria-current]");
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
// and keyboard keep the click. `on` says whether hovering counts just now.
export function hoverMenu(button: HTMLButtonElement, menu: HTMLElement, zones: HTMLElement[], on = () => true): void {
  let timer: ReturnType<typeof setTimeout> | 0 = 0, // a number in the browser; the tests type-check it under Node too
    opened = 0;
  const set = (open: boolean) => {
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
      if (event.pointerType !== "mouse" || button.disabled || !on()) return;
      clearTimeout(timer);
      set(true);
    });
    zone.addEventListener("pointerleave", (event) => {
      if (event.pointerType !== "mouse" || !on()) return;
      clearTimeout(timer);
      timer = setTimeout(() => set(false), 220);
    });
  }
}

// Fit whole rows below the trigger, keeping the selection near the middle.
export function pickerWindow(length: number, index: number, room: number, rowHeight: number): { first: number; count: number } {
  const count = Math.min(length, 13, Math.max(1, Math.floor(room / rowHeight)));
  const first = Math.max(0, Math.min(length - count, index - Math.floor(count / 2)));
  return { first, count };
}

// A select-only combobox. Focus stays on the trigger while the user explores the
// list. Only a click, Enter or Space commits the highlighted option.
export function springPicker(button: HTMLButtonElement): () => void {
  const list = document.getElementById(button.getAttribute("aria-controls")!)!;
  const dialog = button.closest("dialog")!;
  let active: HTMLElement | undefined, listeners: AbortController | undefined, prefix = "", typedAt = 0;
  const options = () => Array.from(list.children) as HTMLElement[];
  const selected = () => options().find((row) => row.dataset.value === button.value);
  function highlight(row: HTMLElement) {
    active?.classList.remove("active");
    active = row;
    row.classList.add("active");
    button.setAttribute("aria-activedescendant", row.id);
    const top = row.offsetTop;
    if (top < list.scrollTop) list.scrollTop = top;
    else if (top + row.offsetHeight > list.scrollTop + list.clientHeight)
      list.scrollTop = top + row.offsetHeight - list.clientHeight;
  }
  function close() {
    listeners?.abort();
    list.hidden = true;
    button.setAttribute("aria-expanded", "false");
    button.removeAttribute("aria-activedescendant");
    prefix = "";
  }
  function open() {
    if (!list.hidden || button.disabled) return;
    list.hidden = false;
    button.setAttribute("aria-expanded", "true");
    const rows = options(), current = selected() || rows[0];
    const height = rows[0].offsetHeight, inset = 2 * (rows[0].offsetTop + list.clientTop);
    const room = dialog.getBoundingClientRect().bottom - list.getBoundingClientRect().top - inset - 8;
    const { first, count } = pickerWindow(rows.length, rows.indexOf(current), room, height);
    list.style.maxHeight = count * height + inset + "px";
    list.scrollTop = first * height;
    // Stagger the visible rows even when opening deep in the aircraft list.
    rows.forEach((row, i) => row.style.setProperty("--drop-step", String(Math.min(5, Math.max(0, i - first)))));
    highlight(current);
    listeners = new AbortController();
    const { signal } = listeners;
    const outside = (e: Event) => {
      if (!button.contains(e.target as Node) && !list.contains(e.target as Node)) close();
    };
    dialog.addEventListener("click", outside, { capture: true, signal });
    dialog.addEventListener("focusin", outside, { signal });
    dialog.addEventListener("close", close, { signal });
    dialog.addEventListener("keydown", (e) => {
      if (e.key === "Escape") {
        e.preventDefault();
        close();
      }
    }, { signal });
  }
  function commit(row: HTMLElement) {
    close();
    button.focus({ preventScroll: true });
    if (button.value === row.dataset.value) return;
    button.value = row.dataset.value!;
    button.dispatchEvent(new Event("change", { bubbles: true }));
  }
  hoverMenu(button, list, [button, list]);
  button.onclick = () => list.hidden ? open() : close();
  // The dialog would otherwise take focus and dismiss the list before click.
  list.onmousedown = (e) => e.preventDefault();
  list.onclick = (e) => {
    const row = (e.target as Element).closest<HTMLElement>('[role="option"]');
    if (row) commit(row);
  };
  button.onkeydown = (e) => {
    if (e.key === "Tab") return close();
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      return list.hidden ? open() : commit(active!);
    }
    const keys = ["ArrowDown", "ArrowUp", "Home", "End"];
    if (!keys.includes(e.key) && e.key.length !== 1) return;
    e.preventDefault();
    open();
    const rows = options(), index = rows.indexOf(active!);
    if (e.key === "Home") highlight(rows[0]);
    else if (e.key === "End") highlight(rows.at(-1)!);
    else if (e.key === "ArrowDown") highlight(rows[Math.min(index + 1, rows.length - 1)]);
    else if (e.key === "ArrowUp") highlight(rows[Math.max(0, index - 1)]);
    else {
      const now = performance.now();
      prefix = (now - typedAt < 700 ? prefix : "") + e.key.toLowerCase();
      typedAt = now;
      const match = rows.find((row) => row.textContent!.toLowerCase().startsWith(prefix));
      if (match) highlight(match);
    }
  };
  // Filtering moves option nodes, and a gallery click can change the value.
  return () => {
    const current = selected();
    for (const row of list.children) row.setAttribute("aria-selected", String(row === current));
    button.innerHTML = current?.innerHTML ?? "<span>No models</span>";
  };
}
/** Fetch each aircraft into the browser's cache once its button can be seen, so that it is there when someone picks it. */
export function fetchSeen(buttons: Iterable<HTMLElement>, id: (button: HTMLElement) => string) {
  if ((navigator as { connection?: { saveData?: boolean } }).connection?.saveData) return;
  const seen = new IntersectionObserver((entries) => {
    for (const { isIntersecting, target } of entries) {
      if (!isIntersecting) continue;
      seen.unobserve(target);
      // One that fails is asked for again when it is picked.
      fetch(`assets/aircraft/${id(target as HTMLElement)}.mesh`, { priority: "low" }).then((r) => r.arrayBuffer()).catch(() => {});
    }
  });
  for (const button of buttons) seen.observe(button);
}
