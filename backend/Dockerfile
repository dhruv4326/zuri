# One image for the API (default command) and the voice agent (python -m app.worker start).
FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
RUN useradd --create-home app
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
# The search model, 135 MB. Copied first so that other code changes do not download it again.
COPY app/__init__.py app/embeddings.py app/
RUN python -m app.embeddings
COPY . .
USER app
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8020"]
