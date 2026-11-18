import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// On the VPS set MINIAPP_OUTDIR=/var/www/vpn-miniapp so build lands where nginx reads.
const outDir = process.env.MINIAPP_OUTDIR || "dist";

export default defineConfig({
  plugins: [react()],
  server: { host: "127.0.0.1" },
  build: {
    outDir,
    emptyOutDir: true,
  },
});
