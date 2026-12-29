FROM node:22-slim AS client
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.13-slim
ENV PYTHONUNBUFFERED=1 COUNTERSIGN_LOG_JSON=true
WORKDIR /app
COPY backend/ backend/
RUN pip install --no-cache-dir -c backend/constraints.txt -e './backend[postgres]'
COPY data/ data/
COPY --from=client /app/frontend/dist frontend/dist
RUN useradd --system app && mkdir var && chown app var
USER app
VOLUME /app/var
EXPOSE 8000
HEALTHCHECK --start-period=30s CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health', timeout=3)"]
CMD ["sh", "-c", "countersign setup --demo && exec countersign serve --host 0.0.0.0"]
