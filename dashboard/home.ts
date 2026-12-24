import { accounts } from "./account.ts";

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

// Start inline on arrival. Only an explicit pause should stick when the hero comes back into view.
// Two players take turns: while one shows a clip, the other has the next one loaded and on its first frame.
const clips = ["reaper", "station-2d", "station-3d"].map((name) => `live/assets/home/${name}.mp4`);
let [film, next] = document.querySelectorAll<HTMLVideoElement>(".film video");
const motion = document.getElementById("motion")!;
film.muted = next.muted = true;
let clip = 0;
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
/** Bring the waiting clip to the front. The old one keeps its last frame until the new one has drawn. */
function turn() {
  if (next.error) return syncFilm(); // it did not load: go round again with this one
  [film, next] = [next, film];
  clip = (clip + 1) % clips.length;
  const front = () => {
    film.classList.add("showing");
    next.classList.remove("showing");
  };
  if (film.readyState >= film.HAVE_CURRENT_DATA) front();
  else film.addEventListener("loadeddata", front, { once: true });
  syncFilm();
}
for (const player of [film, next]) {
  player.addEventListener("play", labelMotion);
  player.addEventListener("pause", labelMotion);
  player.addEventListener("playing", () => {
    document.removeEventListener("click", retryPlayback);
    document.removeEventListener("keydown", retryPlayback);
    const wanted = clips[(clip + 1) % clips.length];
    if (player === film && next.getAttribute("src") !== wanted) {
      next.autoplay = false; // the page sets it on the first player, which must now wait like the other
      next.src = wanted;
    }
  });
  player.addEventListener("ended", turn);
  player.addEventListener("error", () => { if (player === film) motion.hidden = true; });
}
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
