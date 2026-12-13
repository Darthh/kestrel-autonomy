"use strict";

const header = document.getElementById("header");
const notice = document.getElementById("notice");
const menu = document.getElementById("menu");
const navigation = document.getElementById("navigation");

function scrollHeader() {
  header.classList.toggle("solid", window.scrollY > notice.offsetHeight);
}
function hideNotice() {
  notice.hidden = true;
  document.body.classList.add("dismissed");
  scrollHeader();
}
try {
  if (sessionStorage.getItem("kestrel-monte-carlo-notice")) hideNotice();
} catch { /* Storage is optional. */ }
document.getElementById("dismiss").addEventListener("click", () => {
  hideNotice();
  try {
    sessionStorage.setItem("kestrel-monte-carlo-notice", "dismissed");
  } catch { /* Keep it dismissed on this page. */ }
});
scrollHeader();
window.addEventListener("scroll", scrollHeader, { passive: true });

function setMenu(open) {
  menu.setAttribute("aria-expanded", String(open));
  header.classList.toggle("open", open);
}
menu.addEventListener("click", () => {
  const open = !header.classList.contains("open");
  setMenu(open);
  if (open) navigation.querySelector("a").focus({ preventScroll: true });
});
document.addEventListener("click", (event) => {
  if (!menu.contains(event.target)) setMenu(false);
});
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && header.classList.contains("open")) {
    setMenu(false);
    menu.focus();
  }
});
header.addEventListener("focusout", (event) => {
  if (event.relatedTarget && !header.contains(event.relatedTarget)) setMenu(false);
});
matchMedia("(max-width: 960px)").addEventListener("change", () => setMenu(false));

// Start with the still. A deliberate pause takes precedence over scroll and visibility changes.
const film = document.getElementById("flyover");
const motion = document.getElementById("motion");
const reduced = matchMedia("(prefers-reduced-motion: reduce)");
let enabled = !reduced.matches && !navigator.connection?.saveData;
let visible = false;
function syncFilm() {
  if (enabled && visible && !document.hidden) {
    film.play().catch((error) => {
      if (error.name !== "AbortError") enabled = false;
    });
  } else {
    film.pause();
  }
}
function labelMotion() {
  motion.classList.toggle("playing", !film.paused);
  motion.setAttribute("aria-label", film.paused ? "Play background video" : "Pause background video");
}
film.addEventListener("play", labelMotion);
film.addEventListener("pause", labelMotion);
film.addEventListener("error", () => { motion.hidden = true; });
motion.hidden = !film.canPlayType("video/mp4");
motion.addEventListener("click", () => {
  enabled = film.paused;
  syncFilm();
});
reduced.addEventListener("change", () => {
  if (reduced.matches) {
    enabled = false;
    syncFilm();
  }
});
document.addEventListener("visibilitychange", syncFilm);
new IntersectionObserver(([entry]) => {
  visible = entry.isIntersecting;
  syncFilm();
}).observe(document.getElementById("intro"));
