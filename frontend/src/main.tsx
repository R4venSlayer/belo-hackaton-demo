import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import { limpiarAlmacenamientoAnterior } from "./api";
import { aplicarTema, temaGuardado } from "./tema";

aplicarTema(temaGuardado());
limpiarAlmacenamientoAnterior();

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
