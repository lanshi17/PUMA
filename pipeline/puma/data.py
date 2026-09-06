import hashlib
import json
import math
import re
import threading
from collections import Counter
from functools import wraps
from pathlib import Path


def synchronized(method):
    @wraps(method)
    def wrapped(self, *args, **kwargs):
        with self._lock:
            return method(self, *args, **kwargs)

    return wrapped


def terms(text: str) -> list[str]:
    chunks = re.findall(r"[a-z0-9]+|[\u4e00-\u9fff]", text.lower())
    chinese = re.findall(r"[\u4e00-\u9fff]+", text)
    return chunks + [s[i : i + 2] for s in chinese for i in range(len(s) - 1)]


class DataStore:
    def __init__(self, root: Path):
        self._lock = threading.RLock()
        self.root = root
        self._signature = None
        self._records = []
        self._index = {}
        self._documents = []
        self._frequencies = Counter()
        self._manifest = {}
        self._fingerprint = None
        self._record_fingerprint = None
        self._image_cache = {}
        self._retrieval_ready = False

    @synchronized
    def reload(self):
        record_file = self.root / "processed/records.jsonl"
        manifest_file = self.root / "processed/manifest.json"
        signature = tuple(
            (p.stat().st_mtime_ns, p.stat().st_size) if p.exists() else None
            for p in (record_file, manifest_file)
        )
        if signature == self._signature:
            return
        records = []
        digest = hashlib.sha256()
        if record_file.exists():
            with record_file.open("rb") as stream:
                for line in stream:
                    digest.update(line)
                    if line.strip():
                        records.append(json.loads(line))
        self._manifest = json.loads(manifest_file.read_text()) if manifest_file.exists() else {}
        self._records = records
        self._index = {r["id"]: r for r in records}
        self._record_fingerprint = digest.hexdigest() if records else None
        self._documents = []
        self._frequencies = Counter()
        self._retrieval_ready = False
        self._signature = signature

    def _build_retrieval(self):
        if self._retrieval_ready:
            return
        for record in self._records:
            # Held-out records and general/non-obstetric material never become evidence.
            if record.get("split") != "train" or record.get("domain") != "obstetric_text":
                continue
            if not record.get("answer") or not record.get("question"):
                continue
            text = (record["question"] + "\n" + record["answer"])[:1600]
            counts = Counter(terms(text))
            self._documents.append((record, text, counts))
            self._frequencies.update(counts.keys())
        self._retrieval_ready = True

    @property
    def records(self):
        self.reload()
        return self._records

    @property
    @synchronized
    def version(self):
        self.reload()
        # ctime also detects a replacement made while preserving mtime and length.
        fingerprints = []
        for relative in sorted({r["image_path"] for r in self._records if r.get("image_path")}):
            path = (self.root / relative).resolve()
            if not path.is_relative_to(self.root.resolve()):
                raise ValueError("数据图像路径超出数据根目录")
            if not path.is_file():
                fingerprints.append((relative, "missing"))
                continue
            stat = path.stat()
            signature = (stat.st_mtime_ns, stat.st_ctime_ns, stat.st_size)
            cached = self._image_cache.get(relative)
            if not cached or cached[0] != signature:
                with path.open("rb") as stream:
                    digest = hashlib.file_digest(stream, "sha256").hexdigest()
                self._image_cache[relative] = (signature, digest)
            fingerprints.append((relative, self._image_cache[relative][1]))
        self._fingerprint = (
            hashlib.sha256(
                json.dumps(
                    [
                        self._record_fingerprint,
                        fingerprints,
                        self._manifest.get("version"),
                        self._manifest.get("split_policy", {}),
                    ],
                    sort_keys=True,
                ).encode()
            ).hexdigest()
            if self._record_fingerprint
            else None
        )
        return self._fingerprint

    def image_hash(self, relative: str):
        # version refreshes actual file content identities before the run snapshot.
        item = self._image_cache.get(relative)
        if not item:
            raise ValueError("图像没有经过内容校验")
        return item[1]

    @synchronized
    def get(self, record_id: str):
        self.reload()
        return self._index.get(record_id)

    @synchronized
    def catalog(self):
        self.reload()
        sources = self._manifest.get("sources", [])
        if not sources:
            try:
                from puma_data.catalog import SOURCES

                sources = list(SOURCES.values()) if isinstance(SOURCES, dict) else SOURCES
            except ImportError:
                sources = []
        sources = [{"status": "not_downloaded", "downloaded_bytes": 0, **source} for source in sources]
        counts = Counter(r.get("split") for r in self._records)
        summary = {
            "total": len(self._records),
            "train": counts["train"],
            "validation": counts["validation"],
            "test": counts["test"],
            "groups": len({r.get("group_id") for r in self._records}),
            "by_domain": dict(Counter(r.get("domain", "unknown") for r in self._records)),
        }
        warnings = list(self._manifest.get("warnings", []))
        if not self._records:
            warnings.append("尚无已准备数据，请运行 python -m puma_data bootstrap。")
        warnings.append("标签构造问答与原生 VQA 分开统计；自动文本评分不代表临床正确率。")
        return {
            "sources": sources,
            "summary": summary,
            "manifest_version": self.version,
            "prepared_manifest_version": self._manifest.get("version"),
            "warnings": warnings,
        }

    @synchronized
    def retrieve(self, query: str, limit: int = 4, excluded_group: str | None = None):
        self.reload()
        self._build_retrieval()
        query_terms = set(terms(query))
        scored = []
        size = len(self._documents)
        for record, text, counts in self._documents:
            if excluded_group and record.get("group_id") == excluded_group:
                continue
            score = sum(
                math.log(1 + size / (1 + self._frequencies[word])) * counts[word] / (counts[word] + 1.2)
                for word in query_terms
                if word in counts
            ) / (1 + len(text) / 1600)
            if score > 0:
                scored.append((score, record["id"], record, text))
        scored.sort(key=lambda item: (-item[0], item[1]))
        return [
            {"id": r["id"], "source": r["source"], "text": text, "score": round(score, 4)}
            for score, _, r, text in scored[:limit]
        ]

    def evaluation_records(self, split: str, limit: int):
        eligible = [
            r
            for r in self.records
            if r.get("split") == split
            and r.get("domain") == "prenatal_visual"
            and r.get("image_path")
            and r.get("answer")
            and r.get("annotation_type") in {"native_vqa", "label_derived"}
        ]
        # Round-robin independent groups prevents the first article/patient dominating small runs.
        groups = {}
        for record in sorted(eligible, key=lambda r: hashlib.sha256(r["id"].encode()).hexdigest()):
            groups.setdefault(record["group_id"], []).append(record)
        output = []
        while groups and len(output) < limit:
            for group in list(groups):
                output.append(groups[group].pop(0))
                if not groups[group]:
                    del groups[group]
                if len(output) == limit:
                    break
        return output
