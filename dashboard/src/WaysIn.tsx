// Every page says which way in a reader wants (Stage 37): reading the data
// needs nothing; running a station signs in; wanting to run one leads to the
// station planner and the site's page on what a station needs (D-370). A way
// not built yet says so, and links nowhere.

/** The site's page for someone deciding whether to build a station. */
export const JOIN_URL = "https://meridian.org.in/stations/";

export function WaysIn() {
  return (
    <aside className="ways-in" aria-label="Ways in">
      <p>
        <strong>Exploring the data?</strong> Public data is open to read without signing in.
      </p>
      <p>
        <strong>Run a station?</strong> <a href="#/owner">Sign in with your owner key</a>.
      </p>
      <p>
        <strong>Want to run one?</strong> <a href="#/plan">See what would pass over your place</a>, and{" "}
        <a href={JOIN_URL}>what a station needs</a>.
      </p>
    </aside>
  );
}
