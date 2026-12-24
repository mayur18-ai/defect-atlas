# syntax=docker/dockerfile:1
FROM python:3.13-slim AS assets
WORKDIR /bundle
COPY models.sha256 deploy/fetch_models.py ./
RUN python fetch_models.py

FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 ATLAS_DATA=/app/data \
    HOME=/home/atlas OMP_NUM_THREADS=2 MKL_NUM_THREADS=2 OPENBLAS_NUM_THREADS=1
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/* && useradd -m -u 1000 atlas
WORKDIR /app
COPY requirements*.txt ./
RUN python -m pip install --no-cache-dir --only-binary=:all: -r requirements-live.txt
COPY --from=assets /bundle/runtime/ ./
COPY atlas.py download.py patchcore.py live.py inspection_pdf.py viewer.py ./
COPY lab-ui/ lab-ui/
COPY live-ui/ live-ui/
USER atlas
EXPOSE 7860
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
    CMD python -c "import json,urllib.request as u; assert len(json.load(u.urlopen('http://127.0.0.1:7860/api/health',timeout=4))['categories'])==15"
CMD ["python","-m","uvicorn","live:app","--host","0.0.0.0","--port","7860","--limit-concurrency","24","--no-access-log"]
