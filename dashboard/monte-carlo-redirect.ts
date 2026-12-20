// Served pages show Monte Carlo inside the station; opened from disk, this page stands alone.
// A classic script in monte-carlo.html's <head>, so it also runs from file://.
if (window === top && location.protocol !== "file:") {
  location.replace("live/#monte-carlo/" + location.hash.slice(1));
}
