// The reader's theme (D-344): light by default, dark when chosen, remembered.
// public/assets/theme.js sets it before the first paint; this changes it and
// tells the map, which draws its colours from the page's tokens, to redraw.

export type Theme = "light" | "dark";

const KEY = "meridian-theme";

/** Fired on document whenever the theme changes. */
export const THEME_EVENT = "themechange";

export function currentTheme(): Theme {
  return document.documentElement.dataset.theme === "dark" ? "dark" : "light";
}

export function setTheme(theme: Theme): void {
  document.documentElement.dataset.theme = theme;
  try {
    localStorage.setItem(KEY, theme);
  } catch {
    // Storage blocked: the choice holds for this page view only.
  }
  document.dispatchEvent(new CustomEvent(THEME_EVENT, { detail: theme }));
}
