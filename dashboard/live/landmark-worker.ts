// Reads a city's landmarks.bin and spreads its landmarks out for the graphics card, away from the page (beam-scene.ts). First comes the
// file, then the number of each landmark that is wanted. A script and not a module, like the other workers.
{
  type Packed = Awaited<ReturnType<typeof import("./landmarks.ts").readLandmarks>>;
  let packed: Packed;
  const say = (news: import("./landmarks.ts").LandmarkNews, give: Transferable[] = []) => self.postMessage(news, { transfer: give });
  self.onmessage = async ({ data }: MessageEvent<ArrayBuffer | number>) => {
    try {
      const { landmarkMesh, readLandmarks } = await import("./landmarks.ts");
      if (typeof data === "number") {
        const mesh = landmarkMesh({ materials: packed.materials, models: [packed.models[data]] });
        return say({ which: data, mesh }, [mesh.vertices, mesh.indices.buffer]);
      }
      packed = await readLandmarks(data);
      say({ materials: packed.materials, places: packed.models.map(({ entry: { middle, near } }) => ({ middle, near })) });
    } catch (error) {
      say({ error: (error as Error).message });
    }
  };
}
