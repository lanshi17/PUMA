.PHONY: setup pipeline backend frontend data test build

setup:
	uv sync --project pipeline --python 3.12
	npm --prefix frontend ci

pipeline:
	uv run --project pipeline uvicorn puma.app:app --host 127.0.0.1 --port 8000

backend:
	mvn -f backend/pom.xml spring-boot:run

frontend:
	npm --prefix frontend run dev -- --host 127.0.0.1

data:
	uv run --project pipeline python -m puma_data bootstrap

test:
	uv run --project pipeline pytest pipeline/tests
	mvn -f backend/pom.xml test
	npm --prefix frontend run build

build:
	mvn -f backend/pom.xml package
	npm --prefix frontend run build
