# Public Atlas Advocacy Chatbot service: SQLite FTS5 + Vertex AI Gemini + bounded Europe PMC checks.
# Build from the repository root:
#   docker build -f chatbot/Dockerfile -t atlas-chat .
FROM python:3.12-slim-bookworm

WORKDIR /app

COPY chatbot/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt

COPY chatbot /app/chatbot
COPY data /tmp/atlas/data
COPY config /tmp/atlas/config
COPY docs/research /tmp/atlas/docs/research

RUN python /app/chatbot/build_index.py --root /tmp/atlas --out /app/chatbot/atlas_chat.db \
 && rm -rf /tmp/atlas \
 && useradd --create-home --uid 10002 chatbot \
 && chown -R chatbot:chatbot /app

USER chatbot
ENV PYTHONUNBUFFERED=1 \
    CHAT_DB_PATH=/app/chatbot/atlas_chat.db \
    CHAT_GATE_MODEL=gemini-3.1-flash-lite \
    CHAT_SYNTH_MODEL=gemini-3.8-flash \
    CLOUD_ML_REGION=global

EXPOSE 8080
ENTRYPOINT ["python", "-m", "chatbot.server"]
