FROM python:3.12.11-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN groupadd --system cinematch \
    && useradd --system --gid cinematch --create-home cinematch

WORKDIR /app

COPY pyproject.toml requirements.lock README.md ./
COPY config ./config
RUN python -m pip install --no-cache-dir -r requirements.lock

COPY manage.py ./

USER cinematch

EXPOSE 8000
CMD ["python", "manage.py", "runserver", "0.0.0.0:8000"]
