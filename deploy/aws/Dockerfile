FROM python:3.13-slim AS builder
RUN apt-get update && apt-get install -y --no-install-recommends build-essential pkg-config default-libmysqlclient-dev && rm -rf /var/lib/apt/lists/*
WORKDIR /build
COPY requirements.txt requirements-deploy.txt ./
RUN pip wheel --no-cache-dir --wheel-dir /wheels -r requirements-deploy.txt

FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN apt-get update && apt-get install -y --no-install-recommends libmariadb3 && rm -rf /var/lib/apt/lists/*
COPY --from=builder /wheels /wheels
RUN pip install --no-cache-dir /wheels/* && rm -rf /wheels && useradd --uid 10001 --create-home sgr
WORKDIR /app
COPY manage.py ./
COPY config/ ./config/
COPY cuentas/ ./cuentas/
COPY actividades/ ./actividades/
COPY agenda/ ./agenda/
COPY indicadores/ ./indicadores/
COPY organizacion/ ./organizacion/
COPY templates/ ./templates/
RUN mkdir /app/media /app/staticfiles && chown sgr:sgr /app/media /app/staticfiles
USER 10001:10001
EXPOSE 8000
CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "2", "--access-logfile", "-", "--error-logfile", "-"]
