// Keep the pointer on the live Plan control, or on the edge of its scroll area
// until the user brings that control into view.
/** The screen boxes guidePosition reads: DOMRects, or plain objects in the tests. */
export type Box<K extends keyof DOMRect> = Pick<DOMRect, K>;

/** Where the tutorial card and its arrow go; edge says whether the target is scrolled below (1) or above (-1) the rail. */
export interface GuidePlacement {
  left: number;
  top: number;
  x: number;
  y: number;
  angle: number;
  edge: number;
}

export function guidePosition(
  target: Box<"left" | "top" | "bottom" | "width" | "height">,
  rail: Box<"top" | "bottom">,
  card: Box<"width" | "height">,
  width: number,
  height: number
): GuidePlacement {
  const limit = (v: number, max: number) => Math.max(12, Math.min(v, max - 12));
  const top = Math.max(0, Math.min(height, rail.top));
  const bottom = Math.max(0, Math.min(height, rail.bottom));
  const edge = target.bottom > bottom ? 1 : target.top < top ? -1 : 0;
  const center = target.top + target.height / 2;
  if (target.left > card.width + 130) {
    const y = edge ? (edge > 0 ? bottom - 12 : top + 12) : center;
    return {
      left: target.left - card.width - 112,
      top: limit(y - card.height / 2 - edge * 62, height - card.height),
      x: target.left + (edge ? 16 : -4), y, angle: 40 * edge, edge,
    };
  }
  const x = target.left + target.width / 2;
  const down = edge ? edge > 0 : center > height / 2;
  const y = edge ? (down ? bottom - 10 : top + 10) : (down ? target.top - 4 : target.bottom + 4);
  // Short landscape screens have room beside the pointer, not behind it.
  const beside = width >= card.width + 120 && (down ? y : height - y) < card.height + 106;
  const left = limit(beside ? x + 48 : x - card.width / 2, width - card.width);
  const gap = beside ? 0 : 90;
  return {
    left,
    top: limit(down ? y - gap - card.height : y + gap, height - card.height),
    x: beside ? Math.min(x, left - 48) : x,
    y, angle: down ? 90 : -90, edge,
  };
}

/** The plan tutorial's controls, as station.ts drives them. */
export type Tutorial = ReturnType<typeof planTutorial>;

export function planTutorial() {
  const byId = (id: string) => document.getElementById(id)!;
  const guide = byId("tutorialGuide"), rail = byId("rail"), sheet = byId("sheet") as HTMLDialogElement;
  const card = guide.querySelector<HTMLElement>(".tutorial-card")!, arrow = guide.querySelector("svg")!;
  // The aircraft picker, then the preflight and launch buttons: all buttons.
  let step = 0, target: HTMLButtonElement | null | undefined, frame: number | null | undefined;
  function describe(title: string, hint: string) {
    if (byId("tutorialTitle").textContent === title && byId("tutorialHint").textContent === hint) return;
    byId("tutorialStep").textContent = "Tutorial  /  " + step + " of 3";
    byId("tutorialTitle").textContent = title;
    byId("tutorialHint").textContent = hint;
  }
  function position() {
    frame = null;
    if (!step || step === 3) return;
    const rect = target!.getBoundingClientRect(), bounds = rail.getBoundingClientRect();
    const { left, top, x, y, angle, edge } = guidePosition(rect, bounds, card.getBoundingClientRect(), innerWidth, innerHeight);
    if (step === 2) {
      describe(edge > 0 ? "Scroll down in Plan" : edge < 0 ? "Scroll up in Plan" : "Review your plan",
        "Select Review preflight to check the flight details.");
    }
    Object.assign(card.style, { left: left + "px", top: top + "px" });
    Object.assign(arrow.style, { left: x + "px", top: y + "px", transform: "translate(-100%, -50%) rotate(" + angle + "deg)" });
  }
  function refresh() {
    if (step && step !== 3 && !frame) frame = requestAnimationFrame(position);
  }
  const observer = new ResizeObserver(refresh);
  function clearTarget() {
    target?.classList.remove("tutorial-target");
    target?.removeAttribute("aria-describedby");
  }
  function pointTo(control: HTMLButtonElement) {
    clearTarget();
    target = control;
    target.classList.add("tutorial-target");
    target.setAttribute("aria-describedby", "tutorialText");
  }
  function planTarget() {
    return (step === 1 ? byId("aircraft") : rail.querySelector('[data-act="preflight"]')) as HTMLButtonElement;
  }
  function planStep(number: number) {
    step = number;
    document.body.append(guide);
    guide.hidden = false;
    pointTo(planTarget());
    if (number === 1) {
      const example = target!.value === "xbat" ? "Shield AI V-BAT" : "Shield AI X-BAT";
      describe("Choose a different aircraft", "Try " + example + " or pick another model from the list.");
      target!.scrollIntoView({ block: "center" });
    } else {
      describe("Scroll down in Plan", "Select Review preflight to check the flight details.");
    }
    target!.focus({ preventScroll: true });
    refresh();
  }
  function end() {
    if (!step) return;
    step = 0;
    clearTarget();
    target = null;
    observer.disconnect();
    window.removeEventListener("scroll", refresh, true);
    window.removeEventListener("resize", refresh);
    guide.hidden = true;
    document.body.append(guide);
    byId("tutorial").setAttribute("aria-pressed", "false");
  }
  byId("endTutorial").onclick = end;
  document.addEventListener("keydown", (event) => {
    if (step && event.key === "Escape" && !sheet.open) end();
  });
  sheet.addEventListener("close", () => {
    if (step === 3) planStep(2);
  });
  return {
    get active() { return step !== 0; },
    begin() {
      byId("tutorial").setAttribute("aria-pressed", "true");
      window.addEventListener("scroll", refresh, true);
      window.addEventListener("resize", refresh);
      observer.observe(rail);
      observer.observe(card);
      planStep(1);
    },
    refresh() {
      // Editing a plan can replace the entire form, including the highlighted field.
      if (step && step !== 3 && !target!.isConnected) pointTo(planTarget());
      refresh();
    },
    aircraftChosen() {
      if (step === 1) planStep(2);
    },
    preflight() {
      if (!step) return;
      step = 3;
      pointTo(sheet.querySelector<HTMLButtonElement>('[data-act="launch"]')!);
      // Keep the hint with the launch row inside the native dialog. The entire
      // checklist stays readable when the user scrolls back through it.
      card.removeAttribute("style");
      arrow.removeAttribute("style");
      target!.parentElement!.before(guide);
      describe("Start the flight", "Select Launch simulation to begin.");
      target!.focus({ preventScroll: true });
      sheet.scrollTop = sheet.scrollHeight;
    },
    end,
  };
}
