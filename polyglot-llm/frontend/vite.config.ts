import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

const publicPath = process.env.GH_PAGES_PUBLIC_PATH || "./";

export default defineConfig({
  plugins: [react()],
  base: publicPath,
  build: {
    outDir: "dist",
    emptyOutDir: true,
  },
  server: {
    port: 5173,
    proxy: {
      "/api": "http://127.0.0.1:8765",
      "/ws": { target: "ws://127.0.0.1:8765", ws: true },
    },
  },
});
