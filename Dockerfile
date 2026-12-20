FROM python:3.12-slim-bookworm AS deps
WORKDIR /srv
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
COPY requirements.txt .
# Use CPU wheels only. Installing the default Linux x86 wheel can pull CUDA.
RUN --mount=type=cache,target=/root/.cache/pip \
    unset PIP_NO_CACHE_DIR && \
    pip install --only-binary=:all: --index-url https://download.pytorch.org/whl/cpu 'torch==2.16.0' && \
    grep -Ev '^(ruff|pytest)[<=>]' requirements.txt > runtime.txt && \
    pip install --only-binary=:all: -r runtime.txt && pip check

FROM deps AS weights
RUN apt-get update && apt-get install -y --no-install-recommends curl
COPY app/encoder.py app/
COPY spikes/download_model.py spikes/
RUN python -m spikes.download_model

FROM deps AS runtime
ENV HF_HUB_OFFLINE=1 HF_HOME=/tmp/huggingface MATCH_THRESHOLD=0.821 PORT=7860
COPY --from=weights /srv/data/dino data/dino/
COPY app/ app/
ENV OMP_WAIT_POLICY=PASSIVE OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
USER 10001:10001
EXPOSE 7860
HEALTHCHECK --interval=30s --timeout=5s --start-period=150s --retries=3 \
    CMD python -c "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:'+os.environ['PORT']+'/health',timeout=3).close()"
CMD ["python", "-m", "app.serve"]
