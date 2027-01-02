// The loading screen that each simulator's page begins with: what it is doing, how far it is, and what went wrong. loading.css draws it.
const box = document.getElementById("loading")!,
  bar = box.querySelector("progress")!,
  doing = box.querySelector(".doing")!,
  button = box.querySelector("button")!;
/** Checked against what NASA, Guinness, the U.S. Navy, the University of Zurich and the makers published. Each has its year, so that it
 *  stays true when a record falls. */
export const FACTS = [
  "In December 2025 a 3D-printed quadcopter averaged 657 km/h (408 mph). A father and son in South Africa built it in their workshop.",
  "In 2001 a Global Hawk flew from California to Australia in 23 hours. No uncrewed aircraft had crossed the Pacific nonstop before.",
  "In 2025 a solar-powered Zephyr drone stayed in the air for 67 days, longer than any aircraft before it.",
  "NASA planned five flights for its helicopter on Mars. Ingenuity made 72, in air about 1% as dense as Earth’s.",
  "In 2004 NASA’s uncrewed X-43A flew at Mach 9.6, about 7,000 mph.",
  "In 2003 a model airplane weighing 11 pounds crossed the Atlantic in 39 hours, on less than a gallon of fuel.",
  "In 2013 the X-47B became the first uncrewed aircraft to land on an aircraft carrier and catch its wire.",
  "In 2022 a drone that flew itself beat three champion racing pilots. It had learned the course in simulation.",
  "The Black Hornet 4, a helicopter drone that soldiers carry in a pouch, weighs 70 grams. That is little more than an egg.",
  "In 2016 Rwanda opened the first national drone delivery service. Its first job was to bring blood to hospitals.",
];
/** ms that each one stays. */
const READ = 7000;
const fact = box.querySelector(".fact")!;
let told = Math.floor(Math.random() * FACTS.length);
fact.textContent = FACTS[told];
const turning = setInterval(() => {
  fact.classList.add("turning");
  setTimeout(() => {
    fact.textContent = FACTS[(told = (told + 1) % FACTS.length)];
    fact.classList.remove("turning");
  }, 300);
}, READ);

/** What lies under it takes no keys until it has gone. */
const under = [...box.parentElement!.children].filter((e): e is HTMLElement => e !== box && e instanceof HTMLElement);
for (const e of under) e.inert = true;

/** For a page that opens more than one place. */
export function name(title: string, place: string) {
  box.querySelector("strong")!.textContent = title;
  box.style.setProperty("--place", `url(${place})`);
}
/** A share from 0 to 1. It never goes back. */
export function progress(share: number, text?: string) {
  if (text) doing.textContent = text;
  bar.value = Math.max(bar.value, Math.min(1, share));
  box.style.setProperty("--done", `${100 * bar.value}%`);
}
/** Counts a number of jobs as they end, which take the bar from one share to another. */
export function counter(jobs: number, from = 0, to = 1) {
  let ended = 0;
  return () => progress(from + ((to - from) * ++ended) / jobs);
}
/** Let people in before everything has arrived. */
export function offer(enter: () => void) {
  button.textContent = "Start now";
  button.onclick = enter;
  button.hidden = false;
}
export function loaded() {
  if (box.classList.contains("gone") || box.classList.contains("failed")) return;
  progress(1);
  clearInterval(turning);
  for (const e of under) e.inert = false;
  box.classList.add("gone");
  setTimeout(() => (box.hidden = box.classList.contains("gone")), 500);
}
/** It did not load, or broke later. */
export function failed(message: string) {
  for (const e of under) e.inert = true;
  box.hidden = false;
  box.classList.remove("gone");
  box.classList.add("failed");
  doing.setAttribute("role", "alert");
  doing.textContent = message;
  button.textContent = "Reload";
  button.onclick = () => location.reload();
  button.hidden = false;
}
