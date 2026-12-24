import type { Plan, Rect } from "./missions.ts";
import type { CoverageStats, Frame, Summary } from "./recorder.ts";

export type Goal = "search" | "monitor" | "inspect" | "rescue" | "maintain" | "terrain";
/** What the operator asks for. */
export interface Request {
  goal: Goal;
  /** Work window from launch. */
  minutes: number;
  /** Battery kept for landing, percent. */
  reserve: number;
  /** Coverage goal, percent. */
  coverage: number;
}
/** The objective kept with a generated plan. */
export interface Intent extends Request {
  /** Sweeps of the area. */
  passes: number;
}

// Translate a bounded civilian objective into normal, editable station inputs.
// The flight engine owns assignment, energy limits and the return decision.
export const objectives: Record<Goal, string> = {
  search: "Search area",
  monitor: "Monitor area",
  inspect: "Inspect structure",
  rescue: "Search and rescue",
  maintain: "Maintain coverage",
  terrain: "Map terrain",
};

export function checkIntent(p: Plan) {
  if (p.intent === undefined) return;
  const v = p.intent;
  const between = (x: number, lo: number, hi: number) => Number.isInteger(x) && x >= lo && x <= hi;
  if (!v || typeof v.goal !== "string" || !Object.hasOwn(objectives, v.goal) ||
      !between(v.minutes, 2, 90) || !between(v.reserve, 12, 60) ||
      !between(v.coverage, 50, 100) || !between(v.passes, 1, 4))
    throw Error("Check the objective, work window, coverage goal and reserve.");
  if ((["maintain", "monitor"].includes(v.goal) ? v.passes < 2 || p.count < 2 : v.passes !== 1) ||
      (v.goal === "inspect" ? p.skill !== "orbit" : p.skill !== "survey") ||
      (v.goal === "terrain" && !p.grid) || (v.goal === "rescue" && p.id !== "mountain"))
    throw Error("Regenerate the mission after changing its capability, team size or surface.");
}

export function objectivePlan(draft: Plan, request: Request, visibility: number, relief = 0): Plan {
  const { goal, minutes, reserve, coverage } = request;
  const inspect = goal === "inspect";
  const repeated = goal === "maintain" || goal === "monitor";
  const count = inspect ? 1 : Math.max(draft.count, repeated ? 2 : 1);
  const area = (goal === "monitor" && draft.priority ? draft.priority : draft.area).slice() as Rect;
  const [south, west, north, east] = area;
  const width = east - west;
  const window = minutes * 60;
  // Scale the footprint to stay inside the station's row limit. More overlap
  // in mapping mode and at high coverage targets. Round to whole metres.
  const overlap = (goal === "terrain" ? 0.95 : goal === "monitor" ? 1.07 : 1.08) - 0.003 * coverage;
  const swathFactor = 2 * Math.tan(40 * Math.PI / 180) * visibility * overlap;
  const clearance = Math.max(40, Math.ceil(Math.max(width / 47, 20) / swathFactor));
  const alt = Math.max(Math.min(draft.alt, 150), Math.ceil(relief + clearance));
  const intervals = Math.max(1, Math.min(47, Math.floor(width / 20),
    Math.ceil(width / ((alt - relief) * swathFactor))));
  const spacing = Math.max(20, Math.floor(width / intervals), Math.floor(width / 48) + 1);
  const rows = Math.floor(width / spacing + 1e-9) + 1;
  const passTime = (rows * (north - south) + width) / (10 * count);
  const passes = repeated ? Math.min(4, Math.max(2, Math.floor((window - alt / 3) / passTime))) : 1;
  const intent = { goal, minutes, reserve, coverage, passes };
  const p: Plan = {
    ...draft, intent, count, area, alt, spacing, preset: false,
    // These exercises use the sandbox physics. Keep the selected field and any
    // explicitly chosen mixed fleet when the objective supports its size.
    id: goal === "rescue" ? "mountain" : goal === "terrain" ? "forest" :
      inspect ? "offshore" : goal === "maintain" ? "infrastructure" : "sandbox",
    fleet: !inspect && draft.fleet.length === count ? [...draft.fleet] : [],
    skill: inspect ? "orbit" : "survey", loss: count > 1 ? draft.loss : 0,
    sea: 0, grid: goal === "terrain" || draft.grid,
    priority: goal === "monitor" ? null : draft.priority,
  };
  if (inspect) {
    const a = draft.priority || area;
    p.orbit = Math.min(500, Math.max(25, Math.round(Math.min(a[2] - a[0], a[3] - a[1]) / 3)));
    p.dwell = Math.min(600, Math.round(window * 0.75));
  }
  checkIntent(p);
  return p;
}

// Compare measured cell visits to the original objective in replay as well.
export function goalStatus(p: Plan, c: CoverageStats, f: Pick<Frame, "reports">, s: Pick<Summary, "events" | "finished">) {
  const v = p.intent!;
  if (v.goal === "inspect") {
    const done = s.events.some(e => e.kind === "skill" && e.why.includes("orbit complete")) ||
      f.reports[0]?.outcome === "completed";
    return done ? "Orbit complete" : s.finished ? "Orbit incomplete" : "Inspection underway";
  }
  const pct = v.goal === "maintain" ? 100 * c.overlap / c.total :
    v.goal === "monitor" ? 100 * (c.seen - c.stale) / c.total : c.pct;
  const label = v.goal === "maintain" ? "repeat coverage" : v.goal === "monitor" ? "seen in 90 s" : "coverage";
  return `${pct.toFixed(1)}% ${label} · ${pct >= v.coverage ? "goal met" : "goal " + v.coverage + "%"}`;
}

/** What a typed order sets. Settings it does not mention are absent. */
export interface Order extends Partial<Request> {
  area?: Rect;
  count?: number;
  alt?: number;
  /** Each setting read, for the operator to check: [name, value]. */
  read: [name: string, value: string][];
  /** The settings left as they were. */
  kept: string[];
  /** The operator's own words that set nothing. */
  unread: string[];
  /** Settings given two different values, so left as they were. */
  clashes: string[];
}
type Setting = Exclude<keyof Order, "read" | "kept" | "unread" | "clashes">;
type Groups = Record<string, string | undefined>;

// Typed orders are matched against this fixed list of phrases. There is no language model and
// nothing is guessed: words outside the list are handed back, and so is a number whose meaning
// the words around it change ("at 60 m spacing", "at least 20 minutes").
const units = "one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split(" ");
const tens = "twenty thirty forty fifty sixty seventy eighty ninety".split(" ");
const num = `(?:-?\\d+(?:,\\d{3})*(?:\\.\\d+)?|(?:an? |one )?hundred|(?:${tens.join("|")})(?:[ -](?:${units.slice(0, 9).join("|")}))?|${units.join("|")})`;
function number(words = "one") {
  const s = words.toLowerCase().replace(/,/g, "");
  if (/\d/.test(s)) return Number(s);
  if (s.includes("hundred")) return 100;
  return s.split(/[ -]/).reduce((sum, w) => sum + (tens.includes(w) ? 20 + 10 * tens.indexOf(w) : 1 + units.indexOf(w)), 0);
}
const floor = "at least|(?:no|not) less than|no fewer than|no lower than|(?:a )?minimum(?: of)?|or more|or better";
const over = "more than|over|above";
const ceiling = "at most|(?:no|not) more than|no longer than|no later than|no higher than|up to|(?:a )?max(?:imum)?(?: of)?|or less|or fewer";
const under = "less than|fewer than|under|below";
const bound = `(?:${floor}|${over}|${ceiling}|${under})`;
const B = `(?:(?<before>${bound}) )?`;
const N = `(?<n>${num})`;
const P = `${N} ?(?:%|percent|per cent)`;
const M = `(?<unit>m|met(?:er|re)s?|ft|feet|foot)`;
const T = `(?: (?<after>${bound}))?(?: (?:of|from|after) (?:launch|take-?off))?`;
const cell = "(?:battery|charge|power)";
const side = "(?:north|south|east|west)(?:ern)?";
const people = "(?:people|persons?|hikers?|climbers?|swimmers?|survivors?|casualt(?:y|ies))";
const field = "(?:area|field|rectangle|region)";
const O = `(?: of the (?:survey |drawn )?(?:${field}|map))?`;
const hours = (h: string | undefined, minutes: number) => Number((60 * number(h) + minutes).toFixed(2));
const percent = (g: Groups) => number(g.n);
const metres = (g: Groups) => (/^f/i.test(g.unit ?? "") ? Math.round(0.3048 * percent(g)) : percent(g));
const place = (g: Groups) => g.place!.toLowerCase().replace(/ern|[ -]/g, "");

// [setting, phrase, value, the bounds that agree with the setting]. Earlier rules take their words
// first. A null setting is a phrase that only looks like one, handed back whole.
type Rule = [setting: Setting | null, phrase: string, value?: (g: Groups) => string | number, bounds?: string];
const rules = ([
  [null, `(?:start|launch|begin|take ?off|wait|delay|pause|every|each)\\w* (?:(?:in|for|at|with|by) )?(?:${bound} )?(?:${num}|half an|an) ?-?(?:%|percent|hours?|minutes?|mins?)`],
  [null, `(?:${num} ?(?:%|percent|m|minutes?|mins?)? (?:to|or|-|–) |${num} and |\\d+ ?[-–] ?)${num} ?-?(?:%|[a-z]+)`],
  [null, `${side}(?: (?:and|or) ${side})+ (?:half|halves|quarters?)|(?:north|south)[ -]?(?:east|west)(?:ern)? half`],
  ["reserve", `(?:with|keep(?:ing)?|leav(?:e|ing)|sav(?:e|ing)|hold(?:ing)?|maintain(?:ing)?|at|until|reserv(?:e|ing)) ${B}${P} (?:of )?(?:the |its )?${cell}(?: (?:left|remaining|(?:in )?reserve|to spare))?`, percent, `${floor}|${over}`],
  ["reserve", `${B}${P} (?:of )?(?:the |its )?(?:${cell} )?(?:left|remaining|(?:in )?reserve|to spare)`, percent, `${floor}|${over}`],
  ["reserve", `(?:${cell} )?reserve (?:(?:of|at|to|is) )?${B}${P}`, percent, `${floor}|${over}`],
  ["reserve", `(?:when )?(?:the |its )?${cell} (?:(?:is at|at|is|hits|reaches|falls to) )?${B}${P}`, percent, `${floor}|${over}`],
  ["goal", `(?:maintain|keep)(?:ing)?(?= (?:(?:the|full|${bound}|${num} ?(?:%|percent)) )*coverage)|keep(?:ing)?(?= .*\\bcovered)`, () => "maintain"],
  ["coverage", `${B}${P} (?:of )?(?:coverage|covered)(?: goal| target)?`, percent, `${floor}|${over}`],
  ["coverage", `coverage (?:goal |target )?(?:(?:of|to|at|is) )?${B}${P}`, percent, `${floor}|${over}`],
  ["coverage", `(?:cover(?:ing)? )?${B}${P} of(?: the map| (?!(?:the |its )?${cell})|$)`, percent, `${floor}|${over}`],
  ["coverage", `cover(?:ing)? ${B}${P}`, percent, `${floor}|${over}`],
  ["coverage", "(?:full|complete) coverage", () => 100],
  ["minutes", `${B}half(?: an)?[ -]hour${T}`, () => 30, `${ceiling}|${under}`],
  ["minutes", `${B}three quarters of an hour${T}`, () => 45, `${ceiling}|${under}`],
  ["minutes", `${B}(?:a )?quarter(?: of an)? hour${T}`, () => 15, `${ceiling}|${under}`],
  ["minutes", `${B}(?:${N}|an) hours? and a half${T}`, (g) => hours(g.n, 30), `${ceiling}|${under}`],
  ["minutes", `${B}${N} and a half hours${T}`, (g) => hours(g.n, 30), `${ceiling}|${under}`],
  ["minutes", `${B}(?:${N}|an)[ -]?(?:hours?|hrs?|h)(?: ?(?:and )?(?<more>${num}) ?(?:minutes?|mins?|m))?${T}`, (g) => hours(g.n, g.more ? number(g.more) : 0), `${ceiling}|${under}`],
  ["minutes", `${B}${N}[ -]?(?:minutes?|mins?)${T}`, percent, `${ceiling}|${under}`],
  ["count", `(?:(?:launch|send)(?: with)? )?${B}(?:${N}|(?:a )?single)[ -]?(?:drones?|aircraft|uavs?|planes?|vehicles?)`, percent, `${floor}|${ceiling}`],
  ["count", `(?:team|fleet|swarm) of ${B}${N}`, percent, `${floor}|${ceiling}`],
  ["alt", `(?:altitude|height) (?:(?:of|to|at|is) )?${B}${N}(?: ?-?${M})?`, metres, `${floor}|${ceiling}`],
  ["alt", `(?:at|from|fly|stay|climb to) ${B}${N} ?-?${M}(?: (?:altitude|high|up|above (?:base|launch|home)))?`, metres, `${floor}|${ceiling}`],
  ["alt", `${B}${N} ?-?${M} (?:altitude|high|up|above (?:base|launch|home))`, metres, `${floor}|${ceiling}`],
  ["alt", `(?<before>no (?:higher|lower) than) ${N} ?-?${M}`, metres, `${floor}|${ceiling}`],
  ["area", `(?<place>north|south|east|west)(?:ern)? half${O}`, place],
  ["area", `(?<place>(?:north|south)[ -]?(?:east|west)(?:ern)?)(?: (?:quarter|corner|quadrant))?${O}`, place],
  ["area", `(?<place>ne|nw|se|sw) (?:quarter|corner|quadrant)${O}`, (g) => ({ n: "north", s: "south" })[place(g)[0]] + ({ e: "east", w: "west" })[place(g)[1]]!],
  ["area", `(?:the|in) (?:cent(?:re|er)|middle)${O}`, () => "centre"],
  ["area", `(?:whole|entire|full|all(?: of)?(?: the)?) (?:survey )?(?:${field}|map)|everything|everywhere`, () => "whole"],
  [null, `${bound} ${num}`],
  ["goal", `search[ -]and[ -]rescue|rescu(?:e|ing)|(?:for |find(?:ing)? )?(?:(?:the|any) )?(?:(?:missing|lost|stranded|injured) )?${people}`, () => "rescue"],
  ["goal", "inspect(?:ing|ion)?(?: of)?(?: the structure)?|(?:orbit|circl)(?:e|ing)?(?: the structure)?", () => "inspect"],
  ["goal", "monitor(?:ing)?|watch(?:ing)?(?: over)?(?! out)|patrol(?:ling)?|keep(?:ing)? (?:an eye|watch) (?:on|over)", () => "monitor"],
  ["goal", "(?:map|survey|scan)(?:p?ing)? (?:the )?(?:terrain|ground|surface|elevation)|terrain (?:map(?:ping)?|survey)|map(?:ping)?", () => "terrain"],
  ["goal", `search(?:ing)?|look(?:ing)? for|survey(?:ing)?(?! ${field}\\b)|scan(?:ning)?|sweep(?:ing)?|cover(?:ing)?`, () => "search"],
] as Rule[]).map(([setting, phrase, value, bounds]) => ({
  setting, value,
  phrase: RegExp(`(?:\\b|(?=-\\d))(?:${phrase})(?!\\w)`, "gi"),
  bounds: RegExp(`^(?:${bounds})$`, "i"),
}));
// Words that change no setting by themselves.
const filler = /^(?:|a|an|the|and|then|also|only|please|just|i|id|we|us|you|it|its|that|is|are|be|to|of|in|on|for|at|by|with|within|from|over|about|around|roughly|approximately|want|would|like|need|can|could|should|must|lets|have|make|sure|get|go|fly|flying|use|using|send|do|come|back|return|returning|home|land|landing|finish|finished|done|area|field|rectangle|region|survey|coverage|covered|drones|aircraft|team|fleet|swarm|mission|drawn|current)$/i;
const plain = (word: string) => filler.test(word.replace(/[.:"“”'()–—-]/g, ""));
// A refusal covers its clause; a condition, or a "do not" cut off by a comma, the rest of its sentence.
const refusal = /\b(?:do not|not|never|no|nor|without|avoid\w*|except\w*|exclud\w*|skip\w*|ignor\w*|instead|rather than|away from|clear of|stay off|keep out|outside|cancel|stop|forget|cannot|(?:do|ca|wo)nt|\w+n't)\b(?! (?:more|less|fewer|longer|later|lower|higher) than)/i;
const condition = /\b(?:if|unless|once|in case|whenever|when(?! (?:the |its )?battery)|after(?! (?:launch|take)))\b|^(?:please )?(?:do not|don't|never|not|no)$/i;
const title = (s: string) => s[0].toUpperCase() + s.slice(1);
const settings: Record<Setting, [name: string, show: (v: string | number) => string]> = {
  goal: ["Objective", (v) => objectives[v as Goal]],
  area: ["Area", (v) => v === "whole" ? "Whole survey area" : v === "centre" ? "Centre, half as long and half as wide" :
    title(String(v)).replace(/th([ew])/, "th-$1") + (/th[ew]/.test(String(v)) ? " quarter" : " half")],
  minutes: ["Start return by", (v) => v + " min"],
  coverage: ["Coverage goal", (v) => v + "%"],
  reserve: ["Reserve", (v) => v + "%"],
  count: ["Team", (v) => v + " aircraft"],
  alt: ["Altitude", (v) => v + " m above base"],
};
function part([s, w, n, e]: Rect, name: string): Rect {
  const [a, b, c, d] = name === "centre" ? [0.25, 0.25, 0.75, 0.75] :
    [+name.startsWith("north") / 2, +name.endsWith("east") / 2, 1 - +name.startsWith("south") / 2, 1 - +name.endsWith("west") / 2];
  return [s + a * (n - s), w + b * (e - w), s + c * (n - s), w + d * (e - w)];
}

/** Read a typed order against the drawn survey area. */
export function readOrder(text: string, area: Rect): Order {
  const order: Order = { read: [], kept: [], unread: [], clashes: [] };
  const found = new Map<Setting, Map<string | number, string>>();
  for (const sentence of text.replace(/[\0\x01]/g, " ").replaceAll("’", "'").split(/[;!?\n]+|\.(?!\d)/)) {
    let ended = false, refused = false;
    for (const piece of sentence.split(/,(?!\d{3}\b)|\bbut\b/i)) {
      const clause = piece.trim().replace(/\s+/g, " ");
      if (!clause) continue;
      ended ||= condition.test(clause);
      if (ended || refusal.test(clause)) {
        order.unread.push(clause);
        refused = true;
        continue;
      }
      // Words a rule has read become \0, words it has refused \x01.
      let work = clause;
      const cover = (from: number, to: number, mark: string) => { work = work.slice(0, from) + mark.repeat(to - from) + work.slice(to); };
      let hits: { setting: Setting; value: string | number; from: number; to: number }[] = [];
      for (const { setting, phrase, value, bounds } of rules)
        for (const m of work.matchAll(phrase)) {
          const g: Groups = m.groups ?? {}, to = m.index + m[0].length;
          const ok = setting && [g.before, g.after].every((b) => !b || bounds.test(b));
          cover(m.index, to, ok ? "\0" : "\x01");
          if (ok) hits.push({ setting, value: value!(g), from: m.index, to });
        }
      // An unknown word straight after a value may change what it means: "at 60 m spacing".
      hits = hits.filter(({ setting, from, to }) => {
        const next = /^[ -]*([^ \0\x01-]+)/.exec(work.slice(to));
        if (setting === "goal" || !next || plain(next[1])) return true;
        cover(from, to, "\x01");
        return false;
      });
      // "Avoid the jammer, the north half": still the list of things to avoid.
      refused &&= hits.every((h) => h.setting === "area");
      if (refused) {
        order.unread.push(clause);
        continue;
      }
      for (const { setting, value, from, to } of hits)
        found.set(setting, (found.get(setting) ?? new Map()).set(value, clause.slice(from, to).trim()));
      for (const m of work.matchAll(/[^\0]+/g)) {
        const words = m[0].split(" ");
        let from = m.index, to = from + m[0].length;
        while (words.length && plain(words[0])) from += words.shift()!.length + 1;
        while (words.length && plain(words.at(-1)!)) to -= words.pop()!.length + 1;
        if (words.length) order.unread.push(clause.slice(from, to));
      }
    }
  }
  for (const [setting, [name, show]] of Object.entries(settings) as [Setting, (typeof settings)[Setting]][]) {
    const values = found.get(setting) ?? new Map<string | number, string>();
    if (setting === "goal" && values.has("rescue")) values.delete("search"); // "search for missing hikers"
    const [value] = values.keys();
    if (values.size !== 1) order.kept.push(name);
    if (values.size > 1) order.clashes.push(name + ": " + [...values.values()].map((v) => "“" + v + "”").join(" or "));
    if (values.size !== 1) continue;
    order.read.push([name, show(value)]);
    Object.assign(order, { [setting]: setting === "area" ? part(area, String(value)) : value });
  }
  return order;
}

/** The drawn plan with the order's area, team and altitude, ready for objectivePlan(). */
export function orderedDraft(draft: Plan, { area = draft.area, count = draft.count, alt = draft.alt }: Partial<Order>, goal: Goal): Plan {
  let priority = draft.priority;
  if (area !== draft.area && priority) {
    const box = area.map((v, i) => (i < 2 ? Math.max : Math.min)(v, priority![i])) as Rect;
    // An area named in the order replaces the box Monitor would narrow to.
    priority = goal === "monitor" || box[2] - box[0] < 30 || box[3] - box[1] < 30 ? null : box;
  }
  const fleet = draft.fleet.length ? Array.from({ length: count }, (_, i) => draft.fleet[i] || draft.profile) : [];
  return { ...draft, area, priority, count, alt, fleet };
}

/** Where the proposal cannot follow the order's own numbers or the drawn priority box. */
export function departures(draft: Plan, order: Partial<Order>, p: Plan) {
  const notes: string[] = [];
  if ((order.count ?? p.count) !== p.count) notes.push(`You asked for ${order.count} aircraft. This objective flies ${p.count}.`);
  if ((order.alt ?? p.alt) !== p.alt) notes.push(`You asked for ${order.alt} m. Mission Commander plans this objective at ${p.alt} m.`);
  if (order.coverage && p.skill === "orbit") notes.push("An inspection has no coverage goal.");
  if (order.area && draft.priority && String(p.priority) !== String(draft.priority))
    notes.push(p.priority ? "The priority box was cut to the new area." : "The priority box is left out of the new area.");
  return notes;
}
