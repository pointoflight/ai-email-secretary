# Stage 1: Build React frontend
FROM node:20-alpine AS frontend-build
WORKDIR /frontend
COPY dashboard/frontend/package.json dashboard/frontend/package-lock.json* ./
RUN npm install --legacy-peer-deps
COPY dashboard/frontend/ .
RUN npm run build || echo "Frontend build failed, continuing without it"
RUN mkdir -p /frontend/dist

# Stage 2: Python application
FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
    tesseract-ocr \
    tesseract-ocr-rus \
    tesseract-ocr-chi-sim \
    tesseract-ocr-eng \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Copy built frontend into the dashboard directory
COPY --from=frontend-build /frontend/dist/ /app/dashboard/frontend/dist/

ENV PYTHONPATH=/app
ENV PYTHONUNBUFFERED=1
