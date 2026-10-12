"""Hermetic HTTP smoke: Java API + Java SDK -> Python -> a local test-only OpenAI-compatible fixture.

This checks orchestration, student-mailbox authentication, persistence, evaluation locking and the
published SDK contract. It does NOT measure model quality.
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
from typing import ClassVar

import httpx
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
STUDENT_EMAIL = "smoke.student@stu.puma.edu.cn"
AUTH_SECRET = "smoke-only-secret-that-is-definitely-long-enough"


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


def sdk_classpath():
    """The SDK jar plus its only runtime dependency (Jackson), resolved from the local repository."""
    repository = Path.home() / ".m2" / "repository"
    jars = [ROOT / "sdk/java/target/puma-sdk-0.1.0.jar"]
    for pattern in [
        "tools/jackson/core/jackson-core/*/jackson-core-*.jar",
        "tools/jackson/core/jackson-databind/*/jackson-databind-*.jar",
        "com/fasterxml/jackson/core/jackson-annotations/*/jackson-annotations-*.jar",
    ]:
        found = sorted(path for path in repository.glob(pattern) if path.name.endswith(".jar"))
        if not found:
            return None
        jars.append(found[-1])
    if not all(jar.exists() for jar in jars):
        return None
    return os.pathsep.join(str(jar) for jar in jars)


class Fixture(BaseHTTPRequestHandler):
    requests: ClassVar[list] = []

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
    sdk_jar = ROOT / "sdk/java/target/puma-sdk-0.1.0.jar"
    if not sdk_jar.exists():
        raise RuntimeError("Run mvn -f sdk/java/pom.xml package first")
    (ROOT / "artifacts").mkdir(exist_ok=True)
    provider_port, pipeline_port, backend_port = port(), port(), port()
    server = ThreadingHTTPServer(("127.0.0.1", provider_port), Fixture)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    processes = []
    logs = []
    checks = []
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
                   "PUMA_BACKEND_HOST": "127.0.0.1", "PUMA_DB_URL": f"jdbc:h2:file:{directory}/business",
                   "PUMA_AUTH_REQUIRED": "true", "PUMA_AUTH_SECRET": AUTH_SECRET}
            for name, command, url in [
                ("pipeline", [str(ROOT / "pipeline/.venv/bin/uvicorn"), "puma.app:app", "--host", "127.0.0.1", "--port", str(pipeline_port)], f"http://127.0.0.1:{pipeline_port}/v1/health"),
                ("backend", ["java", "-jar", str(jar)], f"http://127.0.0.1:{backend_port}/api/v1/health"),
            ]:
                log = (ROOT / f"artifacts/smoke-{name}.log").open("w")
                logs.append(log)
                process = subprocess.Popen(command, cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT)
                processes.append(process)
                wait_ready(url, process)

            base = f"http://127.0.0.1:{backend_port}"
            with httpx.Client(base_url=base, timeout=30) as anonymous:
                # Access control: health is public, business routes are not.
                assert anonymous.get("/api/v1/health").status_code == 200
                assert anonymous.get("/api/v1/questions").status_code == 401
                assert anonymous.get("/api/v1/questions").json()["code"] == "unauthorized"
                denied = anonymous.post("/api/v1/auth/token", json={"email": "someone@gmail.com"})
                assert denied.status_code == 403, denied.text
                assert denied.json()["code"] == "ineligible_email"
                assert anonymous.post("/api/v1/auth/token", json={"email": "not-an-email"}).status_code == 400
                issued = anonymous.post("/api/v1/auth/token", json={"email": STUDENT_EMAIL})
                assert issued.status_code == 200, issued.text
                assert issued.json()["token_type"] == "Bearer"
                policy = anonymous.get("/api/v1/auth/policy").json()
                assert "stu" in policy["student_label_prefixes"]
                checks.append("student-email access control (401/403/400, token issuance)")

                # 令牌吊销（SPEC C）：在真实进程里，吊销一枚令牌必须让它立刻失效，而其他令牌不受影响。
                doomed = anonymous.post("/api/v1/auth/token", json={"email": STUDENT_EMAIL})
                doomed_headers = {"Authorization": f"Bearer {doomed.json()['token']}"}
                assert anonymous.get("/api/v1/auth/me", headers=doomed_headers).status_code == 200
                revoked = anonymous.post(
                    "/api/v1/auth/revoke", headers=doomed_headers, json={"scope": "token"}
                )
                assert revoked.status_code == 200, revoked.text
                assert revoked.json()["revoked"] == 1, revoked.text
                assert anonymous.get("/api/v1/auth/me", headers=doomed_headers).status_code == 401
                checks.append("token revocation (revoke -> immediate 401, other tokens unaffected)")

            headers = {"Authorization": f"Bearer {issued.json()['token']}"}
            with httpx.Client(base_url=base, timeout=30, headers=headers) as client:
                assert client.get("/api/v1/auth/me").json()["email"] == STUDENT_EMAIL
                health = client.get("/api/v1/health").json()
                assert health["pipeline"]["provider_configured"] is True
                strategies = client.get("/api/v1/strategies").json()["strategies"]
                assert [item["id"] for item in strategies] == ["direct_vqa", "rag_vqa", "staged_agent", "tool_vqa"]
                answer = client.post("/api/v1/questions", data={"question": "Test-only question", "strategy": "staged_agent"},
                                     files={"image": ("fixture.png", (data / "fixture.png").read_bytes(), "image/png")})
                answer.raise_for_status()
                assert answer.status_code == 201
                assert answer.headers["location"] == f"/api/v1/questions/{answer.json()['id']}"
                assert answer.json()["metrics"]["calls"] == 3
                assert answer.json()["abstained"] is True
                history = client.get("/api/v1/questions", params={"limit": 10, "offset": 0}).json()
                assert history["total"] == 1 and history["items"][0]["id"] == answer.json()["id"]
                assert history["limit"] == 10 and history["offset"] == 0
                assert client.get(f"/api/v1/questions/{answer.json()['id']}").status_code == 200
                checks.append("question answering, per-mailbox history paging and read-back")

                assert client.get("/api/v1/datasets").json()["summary"]["total"] == 5
                records = client.get("/api/v1/datasets/records",
                                     params={"split": "validation", "limit": 2, "offset": 1}).json()
                assert records["total"] == 3 and len(records["records"]) == 2
                assert client.get("/api/v1/datasets/image",
                                  params={"record_id": "0"}).headers["content-type"].startswith("image/")
                checks.append("dataset catalogue, paged records and image proxy")

                invalid = client.post("/api/v1/experiments", json={"split": "test", "strategies": ["direct_vqa"], "limit": 2})
                assert invalid.status_code == 422
                run = client.post("/api/v1/experiments", json={"split": "validation", "strategies": ["direct_vqa", "rag_vqa", "staged_agent"], "limit": 3})
                assert run.status_code == 202, run.text
                run_id = run.json()["id"]
                for _ in range(100):
                    result = client.get(f"/api/v1/experiments/{run_id}").json()
                    if result["status"] not in {"running", "queued"}:
                        break
                    time.sleep(.1)
                assert result["status"] == "completed", result
                assert len(result["results"]) == 3
                assert all(r["coverage"] == 0 for r in result["results"])
                selection = client.post(f"/api/v1/experiments/{run_id}/select", json={"strategy": "direct_vqa"})
                selection.raise_for_status()
                test = client.post("/api/v1/experiments", json={"split": "test", "strategies": ["direct_vqa"], "limit": 2,
                                                                "selection_id": selection.json()["selection_id"]})
                assert test.status_code == 202, test.text
                test_id = test.json()["id"]
                for _ in range(100):
                    final = client.get(f"/api/v1/experiments/{test_id}").json()
                    if final["status"] not in {"running", "queued"}:
                        break
                    time.sleep(.1)
                assert final["status"] == "completed", final
                assert len(Fixture.requests) == 20  # 3 chat calls + (1+1+3)*3 validation + 2 test.
                checks.append("three-strategy validation, reference exclusion, locked final test")

                # The published SDK must drive the same live service end to end.
                classpath = sdk_classpath()
                if classpath is None:
                    checks.append("Java SDK end-to-end SKIPPED (sdk jar or Jackson jars not built)")
                    sdk_result = {"skipped": True}
                else:
                    completed = subprocess.run(
                        ["java", "-cp", classpath, str(ROOT / "scripts/sdk_smoke.java"), base, STUDENT_EMAIL,
                         str(data / "fixture.png")],
                        cwd=ROOT, env=env, capture_output=True, text=True, timeout=180, check=False)
                    if completed.returncode != 0:
                        raise RuntimeError(f"SDK smoke failed:\n{completed.stdout}\n{completed.stderr}")
                    sdk_result = json.loads(completed.stdout.strip().splitlines()[-1])
                    assert sdk_result["answer_abstained"] is True
                    assert sdk_result["history_total"] >= 1
                    assert sdk_result["records_returned"] == 2
                    assert sdk_result["image_bytes"] > 0
                    assert sdk_result["experiment_status"] == "completed"
                    assert len(Fixture.requests) == 22  # + 1 direct_vqa ask, + 1 direct_vqa validation item.
                    checks.append("Java SDK: token flow, ask, paging, records, image, experiment polling")

                print(json.dumps({"status": "passed", "fixture_model_calls": len(Fixture.requests),
                                  "sdk": sdk_result, "checks": checks, "scientific_result": False},
                                 ensure_ascii=False))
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
