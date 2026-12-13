FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    GIT_PYTHON_REFRESH=quiet

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir --no-deps -r requirements.txt

COPY . .

RUN useradd --create-home appuser && mkdir /mlflow && chown appuser /mlflow
USER appuser

ARG GIT_COMMIT=unknown
ENV CHARTGEN_GIT_COMMIT=$GIT_COMMIT

EXPOSE 8000
CMD ["uvicorn", "chartgen.api:app", "--host", "0.0.0.0", "--port", "8000"]