.PHONY: setup pipeline backend sdk data test build smoke

setup:
	uv sync --project pipeline --python 3.12
	mvn -q -f sdk/java/pom.xml -DskipTests install

pipeline:
	uv run --project pipeline uvicorn puma.app:app --host 127.0.0.1 --port 8000

backend:
	mvn -f backend/pom.xml spring-boot:run

sdk:
	mvn -f sdk/java/pom.xml package

data:
	uv run --project pipeline python -m puma_data bootstrap

test:
	uv run --project pipeline pytest pipeline/tests
	mvn -f backend/pom.xml test
	mvn -f sdk/java/pom.xml test

build:
	mvn -f sdk/java/pom.xml install
	mvn -f backend/pom.xml package

# Authoritative end-to-end check: Java API -> Python -> local OpenAI-compatible fixture.
smoke: build
	uv run --project pipeline python scripts/smoke_api.py
