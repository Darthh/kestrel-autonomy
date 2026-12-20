export {}; // an ES module: index.html loads it with type="module"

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
matchMedia("(max-width: 960px)").addEventListener("change", () => setMenu(false));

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

// Start inline on arrival. Only an explicit pause should stick when the hero comes back into view.
const film = document.getElementById("flyover") as HTMLVideoElement;
const motion = document.getElementById("motion")!;
film.muted = true;
let enabled = true;
let visible = film.getBoundingClientRect().bottom > 0;
function syncFilm() {
  if (enabled && visible && !document.hidden) {
    film.play().catch((error: Error) => {
      if (error.name === "NotAllowedError") {
        document.addEventListener("click", retryPlayback);
        document.addEventListener("keydown", retryPlayback);
      }
    });
  } else {
    film.pause();
  }
}
function retryPlayback(event: Event) {
  if (!motion.contains(event.target as Node)) syncFilm();
}
function labelMotion() {
  motion.classList.toggle("playing", !film.paused);
  motion.setAttribute("aria-label", film.paused ? "Play background video" : "Pause background video");
}
film.addEventListener("play", labelMotion);
film.addEventListener("pause", labelMotion);
film.addEventListener("error", () => { motion.hidden = true; });

// Load the next opening frame while the current clip plays.
const clips = ["mission-bay", "station-2d", "station-3d"].map((name) => {
  const base = "live/assets/home/" + name;
  return { src: base + ".mp4?v=10s", poster: base + ".webp?v=10s" };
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
}).observe(document.getElementById("intro")!);
