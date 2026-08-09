import { Navigate } from "react-router-dom"

/** Legacy route — Interaction Management lives on Settings with the shared tab bar. */
export default function SettingsInteractionsPage() {
  return <Navigate to="/settings?tab=interactions" replace />
}
