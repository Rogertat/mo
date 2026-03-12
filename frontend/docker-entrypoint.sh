#!/bin/sh
set -e

# Default API_URL for containers that don't set it (e.g. local docker run without -e)
export API_URL="${API_URL:-http://localhost:8000/api}"

# Generate runtime env.js from template using container environment variables
envsubst < /usr/share/nginx/html/env.template.js > /usr/share/nginx/html/env.js

# Start nginx in foreground
exec nginx -g 'daemon off;'
