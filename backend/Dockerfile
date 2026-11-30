FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY requirements-merged.txt ./
RUN pip install --no-cache-dir -r requirements-merged.txt

COPY backend ./backend
COPY services ./services

WORKDIR /app/backend
RUN chmod +x docker-entrypoint.sh

EXPOSE 8000

CMD ["./docker-entrypoint.sh"]
