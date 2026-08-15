// Local dev: point frontend at remote API (no trailing slash — must end with /api)
// Overwritten at container runtime by docker-entrypoint.sh from env.template.js
// Feature flags belong in frontend/.env (VITE_*) or backend/.env — not hardcoded here.
window.__ENV__ = {
  API_URL: "http://localhost:8000/api",
};
