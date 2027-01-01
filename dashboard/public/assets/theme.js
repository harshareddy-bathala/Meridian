/* Meridian dashboard: the theme, decided before the first paint.
 *
 * Loaded in <head> without defer, before the stylesheet applies, so the page
 * never flashes the wrong theme. A file rather than inline script: the
 * content-security policy allows no inline script (D-208).
 *
 * Light unless the reader chose dark with the switch, as on the site (D-344),
 * and under the same storage key, so one choice reads the same in both places
 * when they share an origin.
 */
"use strict";
(function () {
  var theme = null;
  try {
    var stored = localStorage.getItem("meridian-theme");
    if (stored === "light" || stored === "dark") theme = stored;
  } catch (e) {
    /* Storage blocked: the switch still works for this page view. */
  }
  document.documentElement.dataset.theme = theme || "light";
})();
