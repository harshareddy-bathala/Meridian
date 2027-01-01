// Whether this browser can draw the map at all (D-408). MapLibre needs WebGL 2;
// without it the view says so and its table carries the facts.

let answer: boolean | undefined;

function ask(): boolean {
  try {
    const context = document.createElement("canvas").getContext("webgl2");
    // Given back at once: a browser allows a page only a few, and dropping an
    // old one to make room would take the map's own.
    context?.getExtension("WEBGL_lose_context")?.loseContext();
    return context !== null;
  } catch {
    return false;
  }
}

/** Asked of the browser once per page: every ask takes a context of its own. */
export function hasWebGL(): boolean {
  if (typeof document === "undefined") {
    return false;
  }
  answer ??= ask();
  return answer;
}
