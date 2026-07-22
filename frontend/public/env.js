// Local dev: point frontend at remote API (no trailing slash — must end with /api)
// Overwritten at container runtime by docker-entrypoint.sh from env.template.js
window.__ENV__ = {
  API_URL: "http://localhost:8000/api",
  VITE_HEAL_PROOF_ENABLED: "true",
  VITE_LAUNCH_HEAL_PROOF_ENABLED: "true",
};
