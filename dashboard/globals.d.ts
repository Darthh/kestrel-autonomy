// Globals the pages get from classic scripts loaded before them.

/** The Emscripten module built from apps/kestrel_live_wasm.cpp (kestrel_live.js). */
interface KestrelModule {
  cwrap(name: string, returns: "number", args: string[]): (...args: (string | number)[]) => number;
  cwrap(name: string, returns: "string", args: string[]): (...args: (string | number)[]) => string;
  cwrap(name: string, returns: null, args: string[]): (...args: (string | number)[]) => void;
  ccall(name: string, returns: "number", argTypes: string[], args: (string | number | Uint8Array)[]): number;
  ccall(name: string, returns: "string", argTypes: string[], args: (string | number)[]): string;
  ccall(name: string, returns: null, argTypes: string[], args: (string | number)[]): void;
  UTF8ToString(pointer: number): string;
  HEAPF64: Float64Array;
}

/** A live-station preset, written by kestrel_tools.dashboard into presets.js. */
interface KestrelPreset {
  title: string;
  text: string;
}

/** There is a webview in the Windows app (apps/kestrel_app.cpp) and in no browser. */
declare var chrome: { webview?: unknown } | undefined;
/** kestrel_live.js: resolves once the WebAssembly module is instantiated. */
declare var KestrelLive: (options?: object) => Promise<KestrelModule>;
/** presets.js: the scenarios offered in the live station, by name. */
declare var KESTREL_PRESETS: Record<string, KestrelPreset> | undefined;
/** presets.js: the commit the site was built from. */
declare var KESTREL_BUILD: string | null | undefined;
/** data.js: the Monte Carlo results; app.ts gives them their type. */
declare var KESTREL: unknown;
