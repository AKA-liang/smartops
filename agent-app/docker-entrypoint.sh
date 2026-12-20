#!/bin/sh
set -e

mkdir -p /app/uploads/feedback
chown -R nextjs:nodejs /app/uploads
chmod -R u+rwX,g+rwX /app/uploads

echo "[entrypoint] Running Prisma db push..."
cd /app
# In standalone mode, call Prisma through node because .bin may not be available.
node node_modules/prisma/build/index.js db push --skip-generate 2>/dev/null || echo "[entrypoint] Prisma push skipped (DB not ready)"

echo "[entrypoint] Starting Next.js..."
exec "$@"
