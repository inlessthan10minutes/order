# Multi-stage Dockerfile for FastAPI app

# Build stage
FROM python:3.11-slim AS builder
WORKDIR /app
COPY requirements.txt .
RUN pip install --upgrade pip && pip install --user -r requirements.txt
COPY . .

# Runtime stage (minimal)
FROM python:3.11-slim AS runtime
WORKDIR /app
RUN mkdir -p /app && chown root:root /app && chmod 777 /app
COPY --from=builder /app /app
COPY --from=builder /root/.local /root/.local
ENV PATH=/root/.local/bin:$PATH
EXPOSE 8000
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8000"]
