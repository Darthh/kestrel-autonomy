// The film of the landing page, which also plays beside the sign-in form.
export {};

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
function loadNext() {
  const wanted = clips[(clip + 1) % clips.length];
  if (next.getAttribute("src") === wanted) return;
  next.autoplay = false; // the page sets it on the first player, which must now wait like the other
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
  player.addEventListener("play", labelMotion);
  player.addEventListener("pause", labelMotion);
  player.addEventListener("playing", () => {
    document.removeEventListener("click", retryPlayback);
    document.removeEventListener("keydown", retryPlayback);
    if (player === film) loadNext();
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
// The page's autoplay can start the first clip before this script runs, and its "playing" event is then missed.
if (film.readyState > film.HAVE_CURRENT_DATA) loadNext();
document.addEventListener("visibilitychange", syncFilm);
new IntersectionObserver(([entry]) => {
  visible = entry.isIntersecting;
  syncFilm();
}).observe(film.parentElement!);
