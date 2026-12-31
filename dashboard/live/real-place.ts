// The real place behind another page's picture: KestrelBeam's world, with its buildings, trees and photos, on a canvas of its own under
// that page's. It takes much graphics memory, so it is there only while it is looked at.
import { BeamScene } from "./beam-scene.ts";
import type { Vec3 } from "./beam-model.ts";
import type { View } from "./nav-scene.ts";

export class RealPlace {
  scene: BeamScene | null = null;
  /** Whether it can be drawn yet, and whether it could not be loaded. */
  ready = false;
  failed = false;
  private declare above: HTMLElement;
  private declare name: string;
  private declare wake: () => void;
  /** `wake` is called when there is more to see. */
  constructor(above: HTMLElement, name: string, wake: () => void) {
    Object.assign(this, { above, name, wake });
  }
  async open() {
    if (this.scene || this.failed) return;
    const canvas = document.createElement("canvas");
    canvas.className = "real";
    let scene: BeamScene | null = null;
    try {
      scene = this.scene = new BeamScene(canvas);
      canvas.addEventListener("webglcontextlost", () => this.scene === scene && this.close());
      this.above.before(canvas);
      await scene.load(this.name);
      if (this.scene !== scene) return; // closed in the meantime
      scene.setHour(15);
      this.ready = true;
      this.wake();
      // What is coarser stays where these do not load.
      scene.fill(this.wake).catch(() => {});
      scene.lighting(this.wake).catch(() => {});
    } catch (error) {
      if (this.scene !== scene) return; // closed while it loaded
      this.close();
      this.failed = true;
      this.wake();
      console.warn("The real place did not load", error);
    }
  }
  /** Draw it from the page's camera, which looks at `focus` from `distance` metres. `seconds` places the traffic. */
  draw({ eye, axes, lens }: View, focus: Vec3, distance: number, seconds: number) {
    const scene = this.scene!,
      canvas = scene.gl.canvas as HTMLCanvasElement,
      dense = Math.min(devicePixelRatio, scene.small ? 1.5 : 2),
      size = [Math.round(canvas.clientWidth * dense), Math.round(canvas.clientHeight * dense)];
    if (canvas.width !== size[0] || canvas.height !== size[1]) [canvas.width, canvas.height] = size;
    const shot = { eye, ...axes, lens, focus, distance };
    scene.clock = seconds;
    scene.stream(shot, this.wake);
    scene.draw(shot);
  }
  close() {
    const { scene } = this;
    [this.scene, this.ready] = [null, false];
    if (!scene) return;
    (scene.gl.canvas as HTMLCanvasElement).remove();
    scene.gl.getExtension("WEBGL_lose_context")?.loseContext();
  }
}
