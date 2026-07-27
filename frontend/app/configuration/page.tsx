"use client"

import { Navigate } from "react-router-dom"

/** Configuration hub — default to App Integrations. */
export default function ConfigurationPage() {
  return <Navigate to="/configuration/integrations" replace />
}
