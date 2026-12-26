// Landing and crashing, by the same rules in Ukraine Sim, KestrelBeam and V-BAT Sim. They are kinder than real landing gear.

/** Seconds from a crash to the next flight. */
export const AGAIN = 5;
export const countdown = (since: number) => `Restarting in ${Math.max(1, Math.ceil(AGAIN - since))}`;
/** Slower than this, m/s, what stands in the way is a bump and not a crash. */
export const BUMP = 9;
/** The landing help: the fastest that it lets an aircraft sink at a height above the ground, m/s. */
export const flare = (height: number) => 1.1 + Math.max(0, height) * (0.4 + 0.01 * Math.max(0, height));

export interface Touch {
  /** m/s down and along the ground. */
  sink: number;
  speed: number;
  /** Radians that it leans to any side. */
  lean: number;
  /** Metres that the ground rises or falls in a metre. */
  slope: number;
}
/** What is wrong with a touchdown, or "" if it holds. `fast` is the speed at which wheels or skids give way. */
export const touchdown = ({ sink, speed, lean, slope }: Touch, fast: number) =>
  sink > 4.5 ? "Hit the ground too hard" : speed > fast ? "Too fast to land" : lean > 0.5 ? "Not level at touchdown" : slope > 0.08 ? "Ground too uneven to land on" : "";
