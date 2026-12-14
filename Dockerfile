FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 8765

ENV REGISTRY=/data/registry.json
ENV MEMORY=/data/memory.json
ENV HOST=0.0.0.0
ENV PORT=8765

RUN mkdir -p /data

CMD python -m agent_software.cli \
  --registry "$REGISTRY" \
  --memory "$MEMORY" \
  --host "$HOST" \
  --port "$PORT" \
  --frontend /app/frontend
