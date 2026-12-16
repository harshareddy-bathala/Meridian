import { renderToStaticMarkup } from "react-dom/server";
import { expect, it } from "vitest";
import { Nav } from "./Nav";
import { VIEWS } from "./route";

it.each(VIEWS)("links every view once and marks only %s current", (view) => {
  const html = renderToStaticMarkup(<Nav route={{ view, stationId: null }} />);
  expect([...html.matchAll(/href="#\/(\w+)"/g)].map((match) => match[1])).toEqual([...VIEWS]);
  expect(html.match(/aria-current/g)).toHaveLength(1);
  expect(html).toContain(`href="#/${view}" aria-current="page"`);
  expect(html).toContain('aria-controls="views" aria-expanded="false"');
});
