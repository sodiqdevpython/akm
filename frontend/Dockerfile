# AKM MONITORING — frontend (Next.js 16, standalone). Prod'da ../deploy/docker-compose.yml orqali quriladi.
#
# Build vaqtidagi sozlamalar (NEXT_PUBLIC_* — brauzer kodiga yoziladi, keyin o'zgartirib bo'lmaydi):
#   NEXT_PUBLIC_AKM_DRF=1  — haqiqiy backend (Django) bilan ishlaydi (demo dunyo emas)
#   NEXT_PUBLIC_DEMO=0     — demo tugmalari (persona almashtirgich, OneID/E-IMZO mock) yashirin
#   AKM_DRF_URL            — /drf/* → backend /api/* (ichki tarmoq; prod'da bu yo'lni Caddy o'zi yo'naltiradi)

FROM node:24-bookworm-slim AS deps
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund

FROM node:24-bookworm-slim AS build
WORKDIR /app
ARG NEXT_PUBLIC_AKM_DRF=1
ARG NEXT_PUBLIC_DEMO=0
ARG AKM_DRF_URL=http://backend:8000
ENV NEXT_PUBLIC_AKM_DRF=$NEXT_PUBLIC_AKM_DRF \
    NEXT_PUBLIC_DEMO=$NEXT_PUBLIC_DEMO \
    AKM_DRF_URL=$AKM_DRF_URL \
    AKM_STANDALONE=1 \
    NEXT_TELEMETRY_DISABLED=1
COPY --from=deps /app/node_modules ./node_modules
COPY . .
RUN npm run build

FROM node:24-bookworm-slim AS run
WORKDIR /app
ENV NODE_ENV=production \
    NEXT_TELEMETRY_DISABLED=1 \
    PORT=3000 \
    HOSTNAME=0.0.0.0
# konteyner root sifatida ishlamaydi (node — rasmiy image'dagi foydalanuvchi)
COPY --from=build --chown=node:node /app/.next/standalone ./
COPY --from=build --chown=node:node /app/.next/static ./.next/static
COPY --from=build --chown=node:node /app/public ./public
USER node
EXPOSE 3000
HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
  CMD node -e "fetch('http://127.0.0.1:3000/login').then(r=>process.exit(r.ok?0:1)).catch(()=>process.exit(1))"
CMD ["node", "server.js"]
