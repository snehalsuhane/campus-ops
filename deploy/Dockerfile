FROM node:20-slim AS frontend
WORKDIR /build/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim AS runtime
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends postgresql-client && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY campusops campusops
COPY operations operations
COPY datasets datasets
COPY automation automation
COPY scripts/ scripts/
COPY manage.py manage.py
COPY --from=frontend /build/frontend/dist frontend/dist
RUN mkdir -p data
RUN python manage.py train_nlp
RUN python manage.py collectstatic --noinput
EXPOSE 8000
CMD ["gunicorn", "campusops.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "2", "--access-logfile", "-"]
