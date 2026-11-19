import "@fontsource-variable/inter";
import "./base.css";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./App";

const root = document.getElementById("root");
if (!root) throw new Error("ECW: #root element missing");
createRoot(root).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
