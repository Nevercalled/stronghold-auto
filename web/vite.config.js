import { svelte } from "@sveltejs/vite-plugin-svelte";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [svelte()],
  build: {
    outDir: "../build/web",
    emptyOutDir: true,
    lib: {
      entry: "src/main.ts",
      name: "StrongholdWorkbench",
      formats: ["iife"],
      fileName: () => "workbench.js",
      cssFileName: "workbench"
    }
  }
});
