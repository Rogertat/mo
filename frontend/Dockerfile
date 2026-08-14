# ----------------------------
# 1) Build stage (Vite)
# ----------------------------
FROM node:20-alpine AS build

WORKDIR /app

# Copy dependency files first (for caching)
COPY package*.json ./

# Install dependencies
RUN npm install

# Copy rest of source code
COPY . .

# Build Vite production bundle (no build-time API URL; runtime config via env.js)
RUN npm run build


# ----------------------------
# 2) Runtime stage (Nginx)
# ----------------------------
FROM nginx:1.27-alpine AS production

# Install gettext for envsubst (runtime env substitution)
RUN apk add --no-cache gettext

# Remove default nginx html and default server config
RUN rm -rf /usr/share/nginx/html/* \
    && rm -f /etc/nginx/conf.d/default.conf

# Copy custom nginx config (SPA fallback: try_files to index.html for client-side routes)
COPY nginx.conf /etc/nginx/conf.d/default.conf

# Copy build output (includes public/env.js, public/env.template.js from Vite build)
COPY --from=build /app/dist /usr/share/nginx/html

# Do not COPY .env here — it is gitignored and missing in CI.
# Runtime config comes from compose/Swarm env (API_URL, VITE_*, etc.);
# docker-entrypoint.sh loads a baked .env only if you mount/inject one.

# Copy and set entrypoint to generate env.js at container start
COPY docker-entrypoint.sh /docker-entrypoint.sh
RUN chmod +x /docker-entrypoint.sh

EXPOSE 80

ENTRYPOINT ["/docker-entrypoint.sh"]
