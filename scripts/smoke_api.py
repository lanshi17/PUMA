"""Hermetic HTTP smoke: Java -> Python -> a local test-only OpenAI-compatible fixture.

This checks orchestration, persistence and evaluation locking. It does NOT measure model quality.
Run: uv run --project pipeline python scripts/smoke_api.py
"""

import json
import os
import socket
import subprocess
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import httpx
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]


def port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def wait_ready(url, process):
    for _ in range(150):
        if process.poll() is not None:
            raise RuntimeError("Smoke service exited; inspect artifacts/smoke-*.log")
        try:
            if httpx.get(url, timeout=1).status_code == 200:
                return
        except httpx.TransportError:
            pass
        time.sleep(.2)
    raise RuntimeError("Smoke service did not become ready")


class Fixture(BaseHTTPRequestHandler):
    requests = []

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.requests.append(body)
        content = body["messages"][1]["content"]
        assert any(item["type"] == "image_url" for item in content)
        assert "SMOKE_REFERENCE_SENTINEL" not in json.dumps(body)
        response = json.dumps({"choices": [{"message": {"content": json.dumps({
            "answer": "TEST FIXTURE — not a clinical inference", "abstained": True,
            "limitations": ["Hermetic engineering test"], "evidence_ids": [],
        })}}], "usage": {"prompt_tokens": 10, "completion_tokens": 10, "total_tokens": 20}}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(response)))
        self.end_headers()
        self.wfile.write(response)

    def log_message(self, *_args):
        pass


def main():
    jar = ROOT / "backend/target/puma-backend-0.1.0.jar"
    if not jar.exists():
        raise RuntimeError("Run mvn -f backend/pom.xml package first")
    (ROOT / "artifacts").mkdir(exist_ok=True)
    provider_port, pipeline_port, backend_port = port(), port(), port()
    server = ThreadingHTTPServer(("127.0.0.1", provider_port), Fixture)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    processes = []
    logs = []
    try:
        with tempfile.TemporaryDirectory(prefix="puma-http-smoke-") as directory:
            data = Path(directory)
            (data / "processed").mkdir()
            Image.new("RGB", (20, 20), "black").save(data / "fixture.png")
            rows = [{"id": str(i), "source": "test_fixture", "question": "Test-only image question",
                     "answer": "SMOKE_REFERENCE_SENTINEL", "image_path": "fixture.png",
                     "modality": "ultrasound", "domain": "prenatal_visual", "group_id": str(i),
                     "split": "validation" if i < 3 else "test", "annotation_type": "label_derived",
                     "provenance": {"synthetic": True}} for i in range(5)]
            (data / "processed/records.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
            (data / "processed/manifest.json").write_text(json.dumps({"version": "test-only", "sources": [], "warnings": ["TEST ONLY"]}))
            env = {**os.environ, "PUMA_DATA_DIR": directory, "PUMA_API_BASE_URL": f"http://127.0.0.1:{provider_port}/v1",
                   "PUMA_API_KEY": "local-test-fixture", "PUMA_MODEL": "not-a-real-model", "PUMA_API_RETRIES": "0",
                   "PUMA_PIPELINE_URL": f"http://127.0.0.1:{pipeline_port}", "PUMA_BACKEND_PORT": str(backend_port),
                   "PUMA_BACKEND_HOST": "127.0.0.1", "PUMA_DB_URL": f"jdbc:h2:file:{directory}/business"}
            for name, command, url in [
                ("pipeline", [str(ROOT / "pipeline/.venv/bin/uvicorn"), "puma.app:app", "--host", "127.0.0.1", "--port", str(pipeline_port)], f"http://127.0.0.1:{pipeline_port}/v1/health"),
                ("backend", ["java", "-jar", str(jar)], f"http://127.0.0.1:{backend_port}/api/health"),
            ]:
                log = (ROOT / f"artifacts/smoke-{name}.log").open("w")
                logs.append(log)
                process = subprocess.Popen(command, cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT)
                processes.append(process)
                wait_ready(url, process)
            with httpx.Client(base_url=f"http://127.0.0.1:{backend_port}/api", timeout=30) as client:
                health = client.get("/health").json()
                assert health["pipeline"]["provider_configured"] is True
                answer = client.post("/questions", data={"question": "Test-only question", "strategy": "staged_agent"},
                                     files={"image": ("fixture.png", (data / "fixture.png").read_bytes(), "image/png")})
                answer.raise_for_status()
                assert answer.json()["metrics"]["calls"] == 3
                assert answer.json()["abstained"] is True
                assert client.get("/questions").json()[0]["id"] == answer.json()["id"]
                assert client.get("/datasets").json()["summary"]["total"] == 5
                assert client.get("/datasets/image", params={"record_id": "0"}).headers["content-type"].startswith("image/")
                invalid = client.post("/experiments", json={"split": "test", "strategies": ["direct_vqa"], "limit": 2})
                assert invalid.status_code == 422
                run = client.post("/experiments", json={"split": "validation", "strategies": ["direct_vqa", "rag_vqa", "staged_agent"], "limit": 3})
                assert run.status_code == 202, run.text
                run_id = run.json()["id"]
                for _ in range(100):
                    result = client.get(f"/experiments/{run_id}").json()
                    if result["status"] not in {"running", "queued"}:
                        break
                    time.sleep(.1)
                assert result["status"] == "completed", result
                assert len(result["results"]) == 3
                assert all(r["coverage"] == 0 for r in result["results"])
                selection = client.post(f"/experiments/{run_id}/select", json={"strategy": "direct_vqa"})
                selection.raise_for_status()
                test = client.post("/experiments", json={"split": "test", "strategies": ["direct_vqa"], "limit": 2,
                                                        "selection_id": selection.json()["selection_id"]})
                assert test.status_code == 202, test.text
                test_id = test.json()["id"]
                for _ in range(100):
                    final = client.get(f"/experiments/{test_id}").json()
                    if final["status"] not in {"running", "queued"}:
                        break
                    time.sleep(.1)
                assert final["status"] == "completed", final
                assert len(Fixture.requests) == 20  # 3 chat calls + (1+1+3)*3 validation + 2 test.
                print(json.dumps({"status": "passed", "fixture_model_calls": len(Fixture.requests),
                                  "checks": ["multipart Java→Python→provider", "history persistence", "dataset image proxy",
                                             "three-strategy validation", "reference exclusion", "locked final test"],
                                  "scientific_result": False}, ensure_ascii=False))
    finally:
        for process in reversed(processes):
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
        server.shutdown()
        server.server_close()
        for log in logs:
            log.close()


if __name__ == "__main__":
    main()
