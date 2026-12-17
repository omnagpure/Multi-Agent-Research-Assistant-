# Backend image, used for the Hugging Face Spaces fallback (or any Docker host).
# Build and run locally:
#   docker build -t research-api backend
#   docker run -p 7860:7860 --env-file backend/.env research-api
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Install dependencies first, so code changes don't reinstall everything.
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY app ./app

# Hugging Face Spaces runs containers as a non-root user with id 1000.
RUN useradd --create-home --uid 1000 user
USER user

# Spaces expects port 7860; other hosts can override PORT.
ENV PORT=7860
EXPOSE 7860

CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT}"]
