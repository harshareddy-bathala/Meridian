// Whether this browser can draw the map at all (D-408). MapLibre needs WebGL 2;
// without it the view says so and its list carries the facts.

export function hasWebGL(): boolean {
  if (typeof document === "undefined") {
    return false;
  }
  try {
    return document.createElement("canvas").getContext("webgl2") !== null;
  } catch {
    return false;
  }
}
