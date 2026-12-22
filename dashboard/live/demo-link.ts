// #demo links open the simulation lab. A classic script in index.html's <head>, before the page paints.
if (/^#demo(?:@\d+)?$/.test(location.hash)) location.replace("lab.html" + location.hash);

// One script that does not arrive (the host is busy now and then) leaves the page waiting without a
// word. Load it again, once a minute at most, and then say so. This runs before the other scripts.
addEventListener("error", (e) => {
  if (!(e.target instanceof HTMLScriptElement)) return;
  let again = false;
  try {
    again = Date.now() - Number(sessionStorage.getItem("kestrel-reloaded")) > 60000;
    sessionStorage.setItem("kestrel-reloaded", String(Date.now()));
  } catch {} // no storage: never reload in a circle
  if (again) location.reload();
  else {
    const where = document.getElementById("where")!;
    where.setAttribute("role", "alert");
    where.textContent = "Part of the page did not load. Check the connection and reload.";
  }
}, true);
