import { useEffect, useState } from "react";

/** Estado de red del navegador. Solo se usa para avisar y frenar acciones de dinero. */
export function useOnline() {
  const [online, setOnline] = useState(() =>
    typeof navigator === "undefined" ? true : navigator.onLine,
  );
  useEffect(() => {
    const arriba = () => setOnline(true);
    const abajo = () => setOnline(false);
    window.addEventListener("online", arriba);
    window.addEventListener("offline", abajo);
    return () => {
      window.removeEventListener("online", arriba);
      window.removeEventListener("offline", abajo);
    };
  }, []);
  return online;
}
