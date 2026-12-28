// A classic script in index.html's <head>, before the page paints: the intro plays once per session,
// and reduced motion or data saver skips it.
function decideIntro(): void {
  const connection = (navigator as { connection?: { saveData?: boolean } }).connection;
  let skip = !!connection?.saveData || !!window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
  try {
    const storage = window.sessionStorage;
    skip ||= storage.getItem("kestrel-intro") === "1";
    if (!skip) storage.setItem("kestrel-intro", "1");
  } catch {
    // No storage (sandboxed or private mode): the intro still plays, just never remembers.
  }
  if (skip) document.documentElement.classList.add("kestrel-no-intro");
}
decideIntro();
