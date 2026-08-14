import React from "react"
import ReactDOM from "react-dom/client"
import App from "./App"
import { ChunkErrorHandler } from "@/components/chunk-error-handler"
import "./../app/globals.css"

document.title = "TrueMeasure - Analytics Tag Manager"

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <ChunkErrorHandler />
    <App />
  </React.StrictMode>
)
