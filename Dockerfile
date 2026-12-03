FROM python:3.12-slim

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

COPY p005-backend/requirements.txt /app/p005-backend/requirements.txt
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r /app/p005-backend/requirements.txt

COPY public /app/public
COPY p005-backend /app/p005-backend

WORKDIR /app/p005-backend
RUN mkdir -p /app/p005-backend/data

EXPOSE 8000
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1"]
