import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// In development, /api is proxied to Django so the browser only talks to one
// origin — the same shape as production behind Nginx.
// Change the backend port with:  set API_PORT=8001  (Windows)  /  API_PORT=8001 npm run dev
const API = `http://127.0.0.1:${process.env.API_PORT || 8001}`;

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5180,
    strictPort: false,
    proxy: { "/api": API, "/media": API },
  },
});
