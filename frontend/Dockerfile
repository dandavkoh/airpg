# Frontend image (architecture §13): Vite build, served by nginx as non-root on port 8080.
# No build args and no env: the bundle never carries configuration or secrets (check-dist).
FROM node:24-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY . .
# Bundle plus secret/mock check; typecheck and tests run in the validation (tests read ../backend).
RUN npx vite build && node scripts/check-dist.mjs

FROM nginx:1.29-alpine
RUN rm /etc/nginx/conf.d/default.conf
COPY nginx.conf /etc/nginx/nginx.conf
COPY --from=build /app/dist /usr/share/nginx/html
USER nginx
EXPOSE 8080
