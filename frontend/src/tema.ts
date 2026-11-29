export type Tema = "auto" | "claro" | "oscuro";

export function temaGuardado(): Tema {
  try {
    const t = localStorage.getItem("mandale-tema");
    if (t === "claro" || t === "oscuro" || t === "auto") return t;
  } catch {
    // localStorage puede estar bloqueado; seguimos con auto.
  }
  return "auto";
}

/** Aplica el tema al documento. Auto sigue `prefers-color-scheme`. */
export function aplicarTema(t: Tema) {
  const oscuro =
    t === "oscuro" ||
    (t === "auto" &&
      window.matchMedia("(prefers-color-scheme: dark)").matches);
  document.documentElement.dataset.tema = oscuro ? "oscuro" : "claro";
  document.documentElement.style.colorScheme = oscuro ? "dark" : "light";
}
