import { useEffect, useState } from "react";

const API_URL = import.meta.env.VITE_API_URL ?? "/api";

type Estado = "cargando" | "ok" | "error";

export default function App() {
  const [estado, setEstado] = useState<Estado>("cargando");

  useEffect(() => {
    fetch(`${API_URL}/salud`)
      .then((r) => r.json())
      .then((d) => setEstado(d.ok ? "ok" : "error"))
      .catch(() => setEstado("error"));
  }, []);

  return (
    <main style={{ fontFamily: "system-ui, sans-serif", padding: 16, maxWidth: 480, margin: "0 auto" }}>
      <h1>Mándale</h1>
      <p>
        Backend:{" "}
        {estado === "cargando" ? "verificando…" : estado === "ok" ? "en línea ✅" : "sin conexión ⚠️"}
      </p>
    </main>
  );
}
