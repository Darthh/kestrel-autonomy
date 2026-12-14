"use strict";

const header = document.getElementById("header");
const menu = document.getElementById("menu");
const navigation = document.getElementById("navigation");

function scrollHeader() {
  header.classList.toggle("solid", window.scrollY > 0);
}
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

// Start inline on arrival. Only an explicit pause should stick when the hero comes back into view.
const film = document.getElementById("flyover");
const motion = document.getElementById("motion");
film.muted = true;
let enabled = true;
let visible = film.getBoundingClientRect().bottom > 0;
function syncFilm() {
  if (enabled && visible && !document.hidden) {
    film.play().catch((error) => {
      if (error.name === "NotAllowedError") {
        document.addEventListener("click", retryPlayback);
        document.addEventListener("keydown", retryPlayback);
      }
    });
  } else {
    film.pause();
  }
}
function retryPlayback(event) {
  if (!motion.contains(event.target)) syncFilm();
}
function labelMotion() {
  motion.classList.toggle("playing", !film.paused);
  motion.setAttribute("aria-label", film.paused ? "Play background video" : "Pause background video");
}
film.addEventListener("play", labelMotion);
film.addEventListener("pause", labelMotion);
film.addEventListener("error", () => { motion.hidden = true; });

// Load the next opening frame while the current clip plays.
const clips = [
  "mission-bay.mp4?v=mq9-start",
  "station-2d.mp4?v=pullback",
  "lucas.mp4",
  "station-3d.mp4?v=orbit",
].map((file) => {
  const src = "live/assets/home/" + file;
  return { src, poster: src.replace(".mp4", ".webp") };
});
const nextPoster = new Image();
let clip = 0;
film.addEventListener("playing", () => {
  document.removeEventListener("click", retryPlayback);
  document.removeEventListener("keydown", retryPlayback);
  nextPoster.src = clips[(clip + 1) % clips.length].poster;
});
film.addEventListener("ended", () => {
  clip = (clip + 1) % clips.length;
  film.poster = clips[clip].poster;
  film.src = clips[clip].src;
  syncFilm();
});
motion.hidden = !film.canPlayType("video/mp4");
motion.addEventListener("click", () => {
  enabled = film.paused;
  syncFilm();
});
labelMotion();
syncFilm();
document.addEventListener("visibilitychange", syncFilm);
new IntersectionObserver(([entry]) => {
  visible = entry.isIntersecting;
  syncFilm();
}).observe(document.getElementById("intro"));
