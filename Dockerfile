FROM python:3.11-slim

WORKDIR /app

ARG ML=0
COPY requirements.txt requirements-ml.txt ./
RUN if [ "$ML" = "1" ]; then \
      pip install --no-cache-dir -r requirements-ml.txt; \
    else \
      pip install --no-cache-dir -r requirements.txt; \
    fi

COPY main.py parser.py lexicon.py intent_model.py asr.py menu.json ./
COPY model ./model
COPY tools ./tools
COPY static ./static
COPY tests ./tests

ENV DATA_DIR=/data
ENV ASR_BACKEND=browser
ENV WHISPER_MODEL=small
ENV HF_HOME=/data/huggingface
EXPOSE 8000

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
