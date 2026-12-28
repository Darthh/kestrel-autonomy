// The landing page's opening overlay: fades out after the wordmark arrives, or on the first key, click or touch.
export {};

export function startIntro(overlay: HTMLElement) {
  overlay.style.animation = "none";
  const events = ["keydown", "click", "touchstart"];
  let fade: ReturnType<typeof setTimeout> | undefined;
  let hide: ReturnType<typeof setTimeout> | undefined;
  function finish() {
    clearTimeout(fade);
    clearTimeout(hide);
    for (const type of events) document.removeEventListener(type, finish, true);
    overlay.style.display = "none";
    overlay.style.transition = "";
  }
  for (const type of events) document.addEventListener(type, finish, { capture: true, passive: true });
  fade = setTimeout(() => {
    overlay.style.transition = "opacity 0.3s ease";
    overlay.style.opacity = "0";
    hide = setTimeout(finish, 320);
  }, 1600);
}

const overlay = document.getElementById("intro-overlay");
if (overlay && !document.documentElement.classList.contains("kestrel-no-intro")) startIntro(overlay);
