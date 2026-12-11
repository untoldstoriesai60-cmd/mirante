import { cpSync, existsSync, statSync, createReadStream } from "node:fs";
import { extname, join, resolve } from "node:path";
import { defineConfig, type Plugin } from "vite";
import react from "@vitejs/plugin-react";

// CesiumJS precisa de Workers/Assets/Widgets servidos como arquivos estáticos em /cesium
const cesiumSource = resolve(import.meta.dirname, "node_modules/cesium/Build/Cesium");
const MIME: Record<string, string> = {
  ".js": "text/javascript", ".json": "application/json", ".css": "text/css", ".png": "image/png",
  ".jpg": "image/jpeg", ".svg": "image/svg+xml", ".wasm": "application/wasm", ".xml": "application/xml",
};

function cesiumStatic(): Plugin {
  let outDir = "dist";
  return {
    name: "mirante-cesium-static",
    configResolved(cfg) {
      outDir = cfg.build.outDir;
    },
    configureServer(server) {
      server.middlewares.use("/cesium", (req, res, next) => {
        const file = join(cesiumSource, decodeURIComponent((req.url ?? "/").split("?")[0]));
        if (!file.startsWith(cesiumSource) || !existsSync(file) || !statSync(file).isFile()) return next();
        res.setHeader("Content-Type", MIME[extname(file)] ?? "application/octet-stream");
        createReadStream(file).pipe(res);
      });
    },
    writeBundle() {
      for (const d of ["Workers", "ThirdParty", "Assets", "Widgets"]) {
        cpSync(join(cesiumSource, d), resolve(outDir, "cesium", d), { recursive: true });
      }
    },
  };
}

export default defineConfig({
  plugins: [
    react(),
    cesiumStatic(),
  ],
  define: { CESIUM_BASE_URL: JSON.stringify("/cesium") },
  server: {
    port: 3000,
    host: true,
    proxy: { "/api": { target: process.env.MIRANTE_API_URL ?? "http://localhost:8000", changeOrigin: true } },
  },
  preview: { port: 3000 },
  build: {
    chunkSizeWarningLimit: 6000,
    rollupOptions: {
      output: {
        manualChunks(id) {
          if (id.includes("node_modules/cesium") || id.includes("node_modules/@cesium")) return "cesium";
          if (id.includes("node_modules/maplibre-gl")) return "maplibre";
          if (id.includes("node_modules/echarts") || id.includes("node_modules/zrender")) return "echarts";
          if (id.includes("node_modules/cytoscape")) return "cytoscape";
        },
      },
    },
  },
});
