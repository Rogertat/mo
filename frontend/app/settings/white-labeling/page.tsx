import { Navigate } from "react-router-dom"

/** Legacy route — White Labeling lives on Settings with the shared tab bar. */
export default function SettingsWhiteLabelingPage() {
  return <Navigate to="/settings?tab=white_labeling" replace />
}
