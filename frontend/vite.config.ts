import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import { VitePWA } from "vite-plugin-pwa";

export default defineConfig({
  plugins: [
    react(),
    VitePWA({
      registerType: "autoUpdate",
      manifest: {
        name: "Mándale",
        short_name: "Mándale",
        description:
          "Envía dinero entre países de Latinoamérica, rápido y sin sustos.",
        lang: "es",
        dir: "ltr",
        start_url: "/",
        scope: "/",
        display: "standalone",
        orientation: "portrait",
        categories: ["finance"],
        background_color: "#F7F3EC",
        theme_color: "#F7F3EC",
        icons: [
          { src: "/icon-192.png", sizes: "192x192", type: "image/png" },
          { src: "/icon-512.png", sizes: "512x512", type: "image/png", purpose: "any maskable" },
        ],
      },
      workbox: {
        // La API, el admin y los estáticos de Django nunca salen del caché de la PWA
        navigateFallbackDenylist: [/^\/api/, /^\/admin/, /^\/static/],
      },
    }),
  ],
  server: {
    // En desarrollo (npm run dev) la API se redirige al backend local
    proxy: { "/api": "http://localhost" },
  },
});
