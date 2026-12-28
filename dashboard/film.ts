// The film of the landing page, which also plays beside the sign-in form.
export {};

// Start inline on arrival, and pause only while out of view.
// Two players take turns: while one shows a clip, the other has the next one loaded and on its first frame.
const clips = ["reaper", "station-2d", "station-3d", "kestrelnav", "ukraine-sim"].map((name) => `live/assets/home/${name}.mp4`);
let [film, next] = document.querySelectorAll<HTMLVideoElement>(".film video");
film.muted = next.muted = true;
let clip = 0;
let visible = film.getBoundingClientRect().bottom > 0;
function syncFilm() {
  if (visible && !document.hidden) {
    film.play().catch((error: Error) => {
      if (error.name === "NotAllowedError") {
        document.addEventListener("click", syncFilm);
        document.addEventListener("keydown", syncFilm);
      }
    });
  } else {
    film.pause();
  }
}
function loadNext() {
  const wanted = clips[(clip + 1) % clips.length];
  if (next.getAttribute("src") === wanted) return;
  next.src = wanted;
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
  player.addEventListener("playing", () => {
    document.removeEventListener("click", syncFilm);
    document.removeEventListener("keydown", syncFilm);
    if (player === film) loadNext();
  });
  player.addEventListener("ended", turn);
}
const connection = (navigator as { connection?: { saveData?: boolean } }).connection;
if (!connection?.saveData && !window.matchMedia?.("(prefers-reduced-motion: reduce)").matches) {
  film.src = clips[0];
  syncFilm();
  document.addEventListener("visibilitychange", syncFilm);
  new IntersectionObserver(([entry]) => {
    visible = entry.isIntersecting;
    syncFilm();
  }).observe(film.parentElement!);
}
