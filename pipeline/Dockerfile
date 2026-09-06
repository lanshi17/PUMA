FROM python:3.12-slim
WORKDIR /app/pipeline
COPY pyproject.toml uv.lock ./
RUN pip install --no-cache-dir uv
COPY puma ./puma
COPY puma_data ./puma_data
RUN uv sync --frozen --no-dev
ENV PUMA_DATA_DIR=/data
EXPOSE 8000
CMD [".venv/bin/uvicorn", "puma.app:app", "--host", "0.0.0.0", "--port", "8000"]
