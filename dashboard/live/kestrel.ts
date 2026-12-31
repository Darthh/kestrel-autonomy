// Kestrel, the assistant in the corner of every simulator: the K, its chat, and the loop that carries out what Claude asks for.
// worker/kestrel.ts passes the chat on to Claude. The page gives the flight's state and the hands (kestrel-tools.ts).
import { between, located, point, round } from "./kestrel-places.ts";
import type { LatLon } from "./kestrel-places.ts";
import { LONGEST, STEPS } from "./kestrel-tools.ts";
import type { Handlers, SimName, ToolName } from "./kestrel-tools.ts";

export interface Sim<N extends SimName> {
  sim: N;
  /** Questions to start with. */
  ideas: string[];
  /** What Claude is told of the flight with every question. */
  state(): object;
  /** Where the aircraft is, its usual speed in m/s, the share of its battery that is left, and the seconds that a full one lasts. */
  here(): { at: LatLon; cruise?: number; fuel?: number; lasts?: number } | null;
  /** What the autopilot does, for the pilot, or "". */
  doing?(): string;
  tools: Handlers<N>;
}
/** The parts of the Messages API that a chat sends. The SDK's own types would bring Node's into the pages. */
type Block = { type: "text"; text: string } | { type: "tool_use"; id: string; name: string; input: Record<string, unknown> } | { type: "tool_result"; tool_use_id: string; content: string; is_error?: boolean };
interface Message {
  role: "user" | "assistant";
  content: string | Block[];
}
interface Reply {
  content: Block[];
  stop: string | null;
  left?: number;
  most?: number;
  member?: boolean;
}

/** What it says while a tool works. */
const BUSY: Partial<Record<ToolName, string>> = {
  measure: "Measuring", find_places: "Looking at the map", find_buildings: "Searching the buildings", start_flight: "Preparing the aircraft", fly_to: "Setting the course", cruise_around: "Picking a route",
  land: "Planning the landing", plan_mission: "Planning the mission", fly_mission: "Launching",
};
/** Questions and answers that it remembers. */
const MEMORY = 8;
const K = `<svg viewBox="0 0 75 90" aria-hidden="true"><path fill="currentColor" d="M0 6.2H22.6V48.6H37.55L75 89.2H47.72L22.6 61.75V89.2H0ZM100 0C85 4.2 67.1 9.55 54 13.66C41.2 17.67 35.5 20.37 30.94 24.79C28.3 27.34 27.5 29.1 27.5 31.49V41.72H42.15Z"/></svg>`;

let write: (text: string) => void = () => {};
/** Tell the pilot something that happened by itself, like a landing. */
export const note = (text: string) => write(text);

/** Wait for the flight to come to something, and say whether it has. */
export async function until(what: () => unknown, seconds: number) {
  for (const end = performance.now() + 1000 * seconds; performance.now() < end; await new Promise((next) => setTimeout(next, 100))) if (what()) return true;
  return false;
}

/** Distance, bearing, time and battery to a place anywhere. */
export function measure(here: ReturnType<Sim<SimName>["here"]>, input: Record<string, unknown>) {
  const own = input.from_lat === undefined && input.from_lon === undefined;
  if (own && !here) throw new Error("There is no aircraft to measure from. Give from_lat and from_lon.");
  const from = own ? here!.at : point({ lat: input.from_lat, lon: input.from_lon }),
    to = point(input),
    { metres } = between(from, to),
    { cruise, fuel, lasts } = here ?? {},
    seconds = cruise ? metres / cruise : 0;
  return {
    ...located(from, to), nautical_miles: round(metres / 1852, 2), miles: round(metres / 1609.344, 2),
    ...(cruise && { cruise_km_h: round(cruise * 3.6), minutes: round(seconds / 60, 1) }),
    ...(cruise && lasts && (Number.isFinite(lasts) ? { battery_or_fuel_needed_percent: round((100 * seconds) / lasts, 1), left_percent: round(100 * (fuel ?? 1)) } : { battery_or_fuel: "never runs down here" })),
  };
}

async function send(body: object): Promise<Reply> {
  const reply = await fetch("/api/kestrel", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body) }).catch(() => null),
    answer = await reply?.json().catch(() => null);
  // A local copy and the Windows app have pages, but no server behind them.
  if (!reply?.ok || !answer) throw new Error(answer?.error ?? (reply ? "Kestrel answers only on kestrel-autonomy.com." : "Could not reach Kestrel. Check your connection and try again."));
  return answer;
}
/** Ask one question and carry out what comes back until there is an answer in words. */
export async function converse(sim: SimName, history: Message[], question: string, state: object, run: (name: ToolName, input: Record<string, unknown>) => unknown, on: { busy(text: string): void; counted(reply: Reply): void }, ask = send) {
  const messages: Message[] = [...history, { role: "user", content: `<flight_state>${JSON.stringify(state)}</flight_state>\n${question}` }];
  for (let step = 0; step < STEPS; step++) {
    const reply = await ask({ sim, messages });
    on.counted(reply);
    const words = reply.content.flatMap((b) => (b.type === "text" ? [b.text] : [])).join("").trim(),
      calls = reply.stop === "tool_use" ? reply.content.filter((b) => b.type === "tool_use") : [];
    if (reply.stop === "refusal") return "I can’t help with that one. Ask me about the flight, a place or a distance.";
    if (!calls.length) return words || "I have no answer to that. Try asking in another way.";
    messages.push({ role: "assistant", content: reply.content });
    const results: Block[] = [];
    // One after another: a landing may need the flight that the call before it began.
    for (const { id, name, input } of calls) {
      on.busy(BUSY[name as ToolName] ?? "Working");
      try {
        results.push({ type: "tool_result", tool_use_id: id, content: JSON.stringify((await run(name as ToolName, input)) ?? { done: true }) });
      } catch (error) {
        results.push({ type: "tool_result", tool_use_id: id, content: (error as Error).message || "It did not work.", is_error: true });
      }
    }
    messages.push({ role: "user", content: results });
    on.busy("Thinking");
  }
  return "That took too many steps. Ask for a little less at once.";
}

export function kestrel<N extends SimName>(page: Sim<N>) {
  const box = document.createElement("section");
  box.className = "kestrel";
  box.setAttribute("aria-label", "Kestrel, the assistant");
  box.innerHTML = `
    <button type="button" class="kestrel-k" aria-expanded="false" aria-controls="kestrel-chat" title="Ask Kestrel" aria-label="Ask Kestrel">${K}</button>
    <p class="kestrel-news" role="status" hidden></p>
    <div id="kestrel-chat" hidden>
      <div class="kestrel-head">${K}<strong>Kestrel</strong><span class="kestrel-left"></span><button type="button" aria-label="Close Kestrel" title="Close">×</button></div>
      <ol role="log" aria-label="Chat with Kestrel"></ol>
      <p class="kestrel-doing" hidden></p>
      <form><input maxlength="${LONGEST}" autocomplete="off" enterkeyhint="send" placeholder="Fly somewhere, find or ask" aria-label="Message to Kestrel"><button>Send</button></form>
      <p class="kestrel-small">AI. What you write goes to Anthropic. <a class="kestrel-sign" target="_blank" hidden>Sign in for more</a></p>
    </div>`;
  document.querySelector("main")!.append(box);
  const $ = <E extends HTMLElement = HTMLElement>(selector: string) => box.querySelector<E>(selector)!,
    [open, news, chat, log, doing, form, left, sign] = [$(".kestrel-k"), $(".kestrel-news"), $("#kestrel-chat"), $("ol"), $(".kestrel-doing"), $<HTMLFormElement>("form"), $(".kestrel-left"), $<HTMLAnchorElement>(".kestrel-sign")],
    input = $<HTMLInputElement>("input"),
    history: Message[] = [];
  /** What "that one", "the second" and "back there" mean: the chat keeps only words. */
  const recent: { last_found?: object[]; last_destination?: object; newest?: "last_found" | "last_destination" } = {};
  let asking = false,
    quiet = 0;

  // The page listens for keys to fly with. It still hears one that is let go.
  box.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && !chat.hidden) show(false);
    e.stopPropagation();
  });
  box.addEventListener("wheel", (e) => e.stopPropagation(), { passive: true });

  function line(who: "you" | "reply" | "note" | "wrong", text: string) {
    const item = document.createElement("li");
    item.className = who;
    item.textContent = text;
    log.append(item);
    log.scrollTop = log.scrollHeight;
    return item;
  }
  function count({ left: n, most, member }: Pick<Reply, "left" | "most" | "member">) {
    if (n !== undefined) left.textContent = `${n} of ${most} left today`;
    if (member !== undefined) sign.hidden = member;
  }
  async function look() {
    const reply = await fetch("/api/kestrel").catch(() => null),
      answer = await reply?.json().catch(() => null);
    if (reply?.ok && answer) count(answer);
  }
  function show(on: boolean) {
    chat.hidden = !on;
    open.setAttribute("aria-expanded", String(on));
    news.hidden = true;
    if (!on) return void open.focus();
    if (!log.children.length) begin();
    status();
    input.focus();
  }
  function begin() {
    line("reply", "I’m Kestrel. Tell me where to fly, what to find or when to land, or just say “cruise around”. Talk to me however you like.");
    const ideas = document.createElement("li");
    ideas.className = "ideas";
    for (const idea of page.ideas) {
      const button = document.createElement("button");
      button.type = "button";
      button.textContent = idea;
      button.onclick = () => void ask(idea);
      ideas.append(button);
    }
    log.append(ideas);
    void look();
  }
  function status() {
    const now = page.doing?.() ?? "";
    doing.hidden = !now;
    if (doing.textContent !== now) doing.textContent = now;
  }
  setInterval(() => chat.hidden || status(), 500);

  write = (text) => {
    if (log.children.length) line("note", text);
    if (!chat.hidden) return;
    news.textContent = text;
    news.hidden = false;
    clearTimeout(quiet);
    quiet = window.setTimeout(() => (news.hidden = true), 7000);
  };

  async function ask(question: string) {
    if (asking || !question.trim()) return;
    asking = true;
    box.classList.add("asking");
    log.querySelector(".ideas")?.remove();
    line("you", question);
    const wait = line("reply", "Thinking");
    wait.classList.add("wait");
    try {
      const answer = await converse(page.sim, history, question, { ...page.state(), ...recent }, async (name, given) => {
        if (name === "measure") return measure(page.here(), given);
        const act = (page.tools as Record<string, (input: Record<string, unknown>) => unknown>)[name];
        if (!act) throw new Error("This simulator cannot do that.");
        const out = (await act(given)) as { found?: Record<string, unknown>[] } | undefined;
        if (out?.found?.length) Object.assign(recent, { last_found: out.found.map(({ name, floors, where, lat, lon }) => ({ what: name ?? `${floors}-floor building, ${where}`, lat, lon })), newest: "last_found" });
        if (name === "fly_to") Object.assign(recent, { last_destination: { name: given.name, lat: given.lat, lon: given.lon }, newest: "last_destination" });
        return out;
      }, { busy: (text) => (wait.textContent = text), counted: count });
      wait.remove();
      line("reply", answer);
      // Only the words: what the tools said then may be wrong by now.
      history.push({ role: "user", content: question }, { role: "assistant", content: answer });
      history.splice(0, history.length - 2 * MEMORY);
    } catch (error) {
      wait.remove();
      line("wrong", (error as Error).message);
      void look();
    } finally {
      asking = false;
      box.classList.remove("asking");
      status();
      // Setting off gives the focus to the picture.
      if (!chat.hidden && matchMedia("(pointer:fine)").matches) input.focus();
    }
  }

  open.onclick = () => show(!!chat.hidden);
  $(".kestrel-head button").onclick = () => show(false);
  form.onsubmit = (e) => {
    e.preventDefault();
    if (asking) return;
    void ask(input.value);
    input.value = "";
  };
  // In a tab of its own, so that the flight goes on. This page hears of it.
  const { pathname, search, hash } = window === top ? location : top!.location;
  sign.href = `../sign-in.html?next=${encodeURIComponent(pathname + search + hash)}`;
  // account.ts sends this. It lies outside the files that the station keeps for flying offline.
  new BroadcastChannel("kestrel-account").onmessage = () => void look();
}
