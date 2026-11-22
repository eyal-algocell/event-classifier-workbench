import "@fontsource-variable/inter";
import "./theme/tokens.css";
import "./base.css";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./App";

document.documentElement.dataset.theme = localStorage.getItem("ecw.theme") === "dark" ? "dark" : "light";
const root = document.getElementById("root");
if (!root) throw new Error("ECW: #root element missing");
createRoot(root).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
