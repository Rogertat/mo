import { defineConfig } from "vite"
import react from "@vitejs/plugin-react"
import path from "path"

const getHmrHost = () => {
  const envHost = process.env.VITE_HMR_HOST
  if (envHost) {
    return envHost
  }
  return "autoanalyticsdev.xerago.com"
}

export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: {
      "@": path.resolve(__dirname, "."),
    },
  },
  server: {
    port: 3000,
    strictPort: false,
    allowedHosts: [
      "autoanalyticsdev.xerago.com",
      "autoanalyticstest.xerago.com",
      "autoanalyticsdemo.xerago.com",
    ],
    hmr: {
      host: getHmrHost(),
      protocol: "wss",
      port: 443,
    },
  },
})
