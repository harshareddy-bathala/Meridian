import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import { App } from "./App";
import "./tokens.css";
import "./app.css";
import "./navigation.css";
import "./design.css";

const root = document.getElementById("root");
if (root === null) {
  throw new Error("index.html has no #root element");
}

createRoot(root).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
