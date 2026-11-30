FROM python:3.11.14-slim-bookworm

WORKDIR /app

RUN groupadd --system app && useradd --system --gid app --home-dir /app app \
    && mkdir -p /data \
    && chown app:app /data

ARG ML=0
COPY requirements.txt requirements-ml.txt ./
RUN if [ "$ML" = "1" ]; then \
      pip install --no-cache-dir -r requirements-ml.txt; \
    else \
      pip install --no-cache-dir -r requirements.txt; \
    fi

COPY --chown=app:app main.py parser.py lexicon.py intent_model.py asr.py menu.json ./
COPY --chown=app:app model ./model
COPY --chown=app:app static ./static

ENV DATA_DIR=/data
ENV ASR_BACKEND=browser
ENV WHISPER_MODEL=small
ENV HF_HOME=/data/huggingface
EXPOSE 8000

USER app

HEALTHCHECK --interval=30s --timeout=3s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=2)"

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
