// A page that could not be downloaded says so, and the rest of the dashboard
// stays up. A new release replaces the files an open tab still names, so the
// way out is to load the page again.

import { Component, type ReactNode } from "react";

interface BoundaryState {
  failed: boolean;
}

export class ViewBoundary extends Component<{ children: ReactNode }, BoundaryState> {
  override state: BoundaryState = { failed: false };

  static getDerivedStateFromError(): BoundaryState {
    return { failed: true };
  }

  override render(): ReactNode {
    if (!this.state.failed) return this.props.children;
    return (
      <p role="alert">
        This page could not be shown.{" "}
        <button
          type="button"
          className="link"
          onClick={() => {
            window.location.reload();
          }}
        >
          Load it again
        </button>
      </p>
    );
  }
}
