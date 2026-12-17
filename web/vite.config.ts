import { defineConfig } from "vite";

export default defineConfig({
  build: {
    outDir: "../src/avatar/static/dist",
    emptyOutDir: true,
    target: "es2022",
    sourcemap: false,
  },
  server: {
    port: 5173,
    proxy: {
      "/api": "http://127.0.0.1:8790",
      "/ws": { target: "ws://127.0.0.1:8790", ws: true },
    },
  },
});
