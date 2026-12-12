import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "maplibre-gl/dist/maplibre-gl.css";
import "./styles.css";
import "./products.css";
import App from "./App";
import { initAuth } from "./lib/auth";

initAuth()
  .catch((e) => console.error("Falha na autenticação", e))
  .finally(() =>
    createRoot(document.getElementById("root")!).render(
      <StrictMode>
        <App />
      </StrictMode>,
    ),
  );
