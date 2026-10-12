"""一次性探针：未知 split 在 Python 层到底返回什么（先用证据说话，再决定修不修）。"""
import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "pipeline"))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "pipeline" / "tests"))
from fastapi.testclient import TestClient
from test_records_paging import settings_for, record, dataset  # noqa: E402
from puma.app import create_app  # noqa: E402

def main() -> int:
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        app = create_app(settings_for(pathlib.Path(tmp)))
        with TestClient(app, raise_server_exceptions=False) as client:
            for split in ("bogus", "", "train", "TRAIN"):
                params = {} if split == "" else {"split": split}
                r = client.get("/v1/datasets/records", params=params)
                print(f"split={split!r:9} -> {r.status_code} {r.text[:120]}")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
