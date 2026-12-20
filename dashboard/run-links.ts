// Links shared before Monte Carlo moved into the station still open the same run.
// A classic script in index.html's <head>, so the redirect happens before the page paints.
function followRunLink(): void {
  const hash = location.hash.slice(1);
  if (/^[\w-]+\/\d+$/.test(hash) || /^[\w-]+_[\w-]+$/.test(hash) || hash === "nominal") {
    location.replace((location.protocol === "file:" ? "monte-carlo.html#" : "live/#monte-carlo/") + hash);
  } else if (/^monte-carlo(\/|$)/.test(hash)) {
    location.replace("live/#" + hash);
  }
}
followRunLink();
window.addEventListener("hashchange", followRunLink);
