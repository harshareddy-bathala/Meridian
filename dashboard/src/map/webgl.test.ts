import { afterEach, describe, expect, it, vi } from "vitest";

// A browser allows a page about sixteen WebGL contexts and takes the oldest
// back to make room for another: asked on every render, this took the map's.
describe("asking whether the browser has WebGL", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.resetModules();
  });

  it("is done once, and gives its context back", async () => {
    const loseContext = vi.fn();
    const getContext = vi.fn(() => ({ getExtension: () => ({ loseContext }) }));
    vi.stubGlobal("document", { createElement: () => ({ getContext }) });
    const { hasWebGL } = await import("./webgl");
    expect([hasWebGL(), hasWebGL(), hasWebGL()]).toEqual([true, true, true]);
    expect(getContext).toHaveBeenCalledTimes(1);
    expect(loseContext).toHaveBeenCalledTimes(1);
  });

  it("is no without one, or without a page", async () => {
    vi.stubGlobal("document", { createElement: () => ({ getContext: () => null }) });
    expect((await import("./webgl")).hasWebGL()).toBe(false);
    vi.resetModules();
    vi.stubGlobal("document", undefined);
    expect((await import("./webgl")).hasWebGL()).toBe(false);
  });
});
