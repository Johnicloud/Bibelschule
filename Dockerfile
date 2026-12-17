# Die ganze Bibelschule in EINEM Container (Entwicklung am Mac). Im Betrieb läuft dasselbe ohne Docker in einem
# LXC (deploy/lxc/). Früher: 18 Container, ein eigener je Dienst.

FROM node:20-alpine AS oberflaeche
WORKDIR /bau
COPY kern/frontend/package.json kern/frontend/package-lock.json ./
RUN npm ci
COPY kern/frontend/ ./
RUN npm run build \
    && find dist -type f \( -name '*.js' -o -name '*.css' -o -name '*.html' -o -name '*.svg' -o -name '*.json' \) -exec gzip -9 -k {} \;

FROM python:3.12-slim
# Texterkennung (Skripte, Bibel-Faksimile): ocrmypdf + Tesseract mit den genauen Sprachdaten aus tessdata_best,
# deu_latf und Fraktur für Fraktur-Druck (siehe bibel_app/adapters/outbound/fraktur_ocr.py).
RUN apt-get update && apt-get install -y --no-install-recommends ocrmypdf tesseract-ocr-deu ghostscript pngquant curl ca-certificates \
    && for f in deu deu_latf script/Fraktur; do \
         curl -fsSL -o /usr/share/tesseract-ocr/5/tessdata/$(basename $f).traineddata \
           https://github.com/tesseract-ocr/tessdata_best/raw/main/$f.traineddata; done \
    && apt-get purge -y curl && apt-get autoremove -y && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY server/requirements.txt server/requirements.txt
RUN pip install --no-cache-dir -r server/requirements.txt
COPY . .
COPY --from=oberflaeche /bau/dist kern/frontend/dist
ENV DATEN=/app/data MALLOC_ARENA_MAX=2 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app/server
EXPOSE 8170
CMD ["python", "-m", "server_app.main"]
