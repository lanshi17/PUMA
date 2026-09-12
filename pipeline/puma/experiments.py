import asyncio
import hashlib
import json
import re
import tempfile
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path

from .agent import PROTOCOL_VERSION, Agent
from .images import image_from_record
from .measure_tool import HeadCircumferenceTool
from .provider import ProviderError
from .schemas import ExperimentRequest
from .scoring import aggregate, lockable_censoring, paired_comparisons, score_answer


def now():
    return datetime.now(UTC).isoformat()


def atomic_json(path: Path, value: dict):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=path.parent, suffix=".tmp", delete=False
    ) as stream:
        temporary = Path(stream.name)
        json.dump(value, stream, ensure_ascii=False, indent=2)
    try:
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


class ExperimentManager:
    def __init__(self, agent: Agent):
        self.agent = agent
        self.root = agent.data.root / "experiments"
        self.tasks: set[asyncio.Task] = set()
        self.lock = asyncio.Lock()
        self.measurement = HeadCircumferenceTool(agent.data.root)

    def fingerprint(self):
        settings = self.agent.provider.settings
        config = {
            "protocol": PROTOCOL_VERSION,
            "manifest_version": self.agent.data.version,
            "model": settings.model,
            "endpoint": settings.api_base_url.rstrip("/"),
            "max_output_tokens": settings.max_output_tokens,
            "temperature": 0,
            "api_retries": settings.api_retries,
            "api_timeout_seconds": settings.api_timeout_seconds,
            "image_transform": "rgb-png-1600-v1",
            "retrieval": "train-obstetric-lexical-v1",
            "scoring": "normalized-em-f1-hc2mm-censored-loosematch-v3",
            "answer_format": "short-label-first-v1",
            "measurement_tool": (
                f"{self.measurement.model_id}|min_cov={self.measurement.min_coverage}|views=bestof6"
                if self.measurement.available
                else "unavailable"
            ),
        }
        return hashlib.sha256(json.dumps(config, sort_keys=True).encode()).hexdigest()

    def path(self, run_id: str, selection=False):
        if not re.fullmatch(r"[a-f0-9]{32}", run_id):
            raise ValueError("无效的实验标识")
        return self.root / ("selections" if selection else "runs") / f"{run_id}.json"

    def get(self, run_id: str, selection=False):
        path = self.path(run_id, selection)
        if not path.is_file():
            raise FileNotFoundError("实验或选优记录不存在")
        return json.loads(path.read_text())

    def list_runs(self):
        directory = self.root / "runs"
        if not directory.exists():
            return []
        paths = sorted(directory.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)[:100]
        return [json.loads(path.read_text()) for path in paths]

    def recover(self):
        for run in self.list_runs():
            if run["status"] in {"queued", "running"}:
                run.update({"status": "interrupted", "error": "服务重启中断了实验；已保留阶段结果。"})
                atomic_json(self.path(run["id"]), run)

    async def close(self):
        for task in self.tasks:
            task.cancel()
        if self.tasks:
            await asyncio.gather(*self.tasks, return_exceptions=True)

    async def start(self, request: ExperimentRequest):
        self.agent.provider.require_configuration()
        if "tool_vqa" in request.strategies and not self.measurement.available:
            raise ProviderError("tool_vqa 策略需要 CV 测量权重(data/analysis/hc18-unet/weights.pt),当前缺失", 503)
        async with self.lock:
            if any(not task.done() for task in self.tasks):
                raise ProviderError("已有实验运行中，请等待完成后再启动", 409)
            selection = None
            if request.split == "test":
                if not request.selection_id:
                    raise ValueError("测试集评测必须先锁定已完成的验证集实验")
                selection = self.get(request.selection_id, selection=True)
                if selection["config_fingerprint"] != self.fingerprint():
                    raise ValueError("数据、模型或评测配置已变化，请重新进行验证与选优")
                if selection.get("test_run_id"):
                    raise ValueError("该锁定配置已启动过最终测试；请查看原实验，勿反复调优测试集")
                if request.strategies != [selection["strategy"]]:
                    raise ValueError("最终测试只能运行锁定的策略")
            records = self.agent.data.evaluation_records(request.split, request.limit)
            if not records:
                raise ValueError("该分区没有可评分的产前超声图像问答，请先下载并准备数据")
            run_id = uuid.uuid4().hex
            run = {
                "id": run_id,
                "status": "queued",
                "split": request.split,
                "created_at": now(),
                "strategies": request.strategies,
                "limit": request.limit,
                "progress": {"completed": 0, "total": len(records) * len(request.strategies)},
                "results": [],
                "manifest_version": self.agent.data.version,
                "model": self.agent.provider.settings.model,
                "config_fingerprint": self.fingerprint(),
                "record_ids": [r["id"] for r in records],
                "image_hashes": {
                    r["image_path"]: self.agent.data.image_hash(r["image_path"]) for r in records
                },
                "protocol": PROTOCOL_VERSION,
                "prediction_schema": 2,
                "notes": [
                    "token F1/精确匹配属于自动文本评分，不代表临床正确率。",
                    "按组抽取样本；小样本差异不能证明框架普遍优越。",
                    "三种策略共享同一每题输出 token 预算；分阶段按 1/4、1/2、1/4 分配。输入 token 与实际消耗另外统计。",
                    "每题最多 240 秒;直接/RAG/工具 1 次、分阶段 3 次逻辑调用,重试计入调用数;tool_vqa 另含一次确定性 CV 测量工具预调用,工具失败降级为无工具直答并记录在阶段里。",
                    "token 用量依赖供应商返回的 usage；未报告的用量不可视为免费。",
                    "contains_match/reference_coverage 是词面包含与别名信号，仅用于识别文本评分伪影；等价的语义判定需离线 LLM 判分或医师盲评，不代表临床正确。",
                ],
                "selection_id": request.selection_id,
            }
            atomic_json(self.path(run_id), run)
            if selection:
                selection["test_run_id"] = run_id
                atomic_json(self.path(request.selection_id, selection=True), selection)
            task = asyncio.create_task(self.execute(run, records))
            self.tasks.add(task)
            task.add_done_callback(self.tasks.discard)
            return run

    async def execute(self, run: dict, records: list[dict]):
        predictions = {s: [] for s in run["strategies"]}
        artifact = self.root / "predictions" / f"{run['id']}.jsonl"
        artifact.parent.mkdir(parents=True, exist_ok=True)
        run["status"] = "running"
        atomic_json(self.path(run["id"]), run)
        try:
            # Interleave strategies per image to reduce temporal/provider ordering bias.
            for record_index, record in enumerate(records):
                if self.fingerprint() != run["config_fingerprint"]:
                    raise ValueError("数据或配置在评测期间变化，已停止以保证可复现")
                image_url = image_from_record(
                    self.agent.data.root,
                    record["image_path"],
                    self.agent.provider.settings.max_image_bytes,
                    expected_sha256=run["image_hashes"][record["image_path"]],
                )
                order = (
                    run["strategies"][record_index % len(run["strategies"]) :]
                    + run["strategies"][: record_index % len(run["strategies"])]
                )
                for strategy in order:
                    started = time.perf_counter()
                    prediction = {
                        "record_id": record["id"],
                        "group_id": record["group_id"],
                        "strategy": strategy,
                        "annotation_type": record.get("annotation_type", "unknown"),
                        "reference": record["answer"],
                    }
                    try:
                        # The reference, split, filenames and source captions never enter inference.
                        answer = await self.agent.answer(
                            record["question"],
                            strategy,
                            image_url,
                            excluded_group=record["group_id"],
                            measurement_tool=(
                                (lambda q, path=record["image_path"]: self.measurement.observe(q, path))
                                if strategy == "tool_vqa"
                                else None
                            ),
                        )
                        prediction.update(
                            {
                                "answer": answer["answer"],
                                "abstained": answer["abstained"],
                                "limitations": answer.get("limitations", []),
                                "metrics": answer["metrics"],
                            }
                        )
                        if strategy == "tool_vqa":
                            prediction["tool_observation"] = answer.get("tool_observation")
                    except ProviderError as exc:
                        prediction.update(
                            {
                                "answer": "",
                                "abstained": True,
                                "error": str(exc),
                                "censored": exc.transient,
                                "metrics": {
                                    **exc.metrics,
                                    "latency_ms": round((time.perf_counter() - started) * 1000),
                                },
                            }
                        )
                    prediction.update(
                        score_answer(prediction["answer"], record["answer"], prediction["abstained"])
                    )
                    predictions[strategy].append(prediction)
                    with artifact.open("a", encoding="utf-8") as stream:
                        stream.write(json.dumps(prediction, ensure_ascii=False) + "\n")
                    run["progress"]["completed"] += 1
                    run["results"] = [aggregate(s, rows) for s, rows in predictions.items() if rows]
                    atomic_json(self.path(run["id"]), run)
            run["status"] = "completed"
            run["completed_at"] = now()
            run["comparisons"] = paired_comparisons(predictions)
            valid = [r for r in run["results"] if r["errors"] == 0 and lockable_censoring(r)]
            if valid and run["split"] == "validation":
                best = max(valid, key=lambda r: (r["token_f1"], r["exact_match"], -r["mean_latency_ms"]))
                run["recommendation"] = best["strategy"]
                run["recommendation_basis"] = (
                    "当前验证样本的 token F1 优先，其次精确匹配、延迟；需检查分层指标和置信区间，不代表临床最优。"
                )
            if not valid:
                run.update({"status": "failed", "error": "所有策略均出现调用错误或删失比例过高，未产生可锁定的完整比较。"})
        except asyncio.CancelledError:
            run.update({"status": "interrupted", "error": "服务停止，实验中断；预测记录已保留。"})
            raise
        except (ValueError, OSError, ProviderError) as exc:
            run.update({"status": "failed", "error": str(exc)[:500]})
        except Exception:  # noqa: BLE001 -- background task must persist its terminal state without echoing internals
            run.update({"status": "failed", "error": "实验执行异常，请检查服务日志与数据格式。"})
        finally:
            atomic_json(self.path(run["id"]), run)

    async def select(self, run_id: str, strategy: str):
        async with self.lock:
            return self._select(run_id, strategy)

    def _select(self, run_id: str, strategy: str):
        run = self.get(run_id)
        if run["status"] != "completed" or run["split"] != "validation":
            raise ValueError("仅可锁定已完成的验证集实验")
        if run["config_fingerprint"] != self.fingerprint():
            raise ValueError("验证完成后数据或配置已变化，请重新验证")
        result = next((r for r in run["results"] if r["strategy"] == strategy), None)
        if not result or result["errors"] or result["groups"] < 2:
            raise ValueError("所选策略必须完成无调用错误的评测，且至少包含两个独立数据组")
        if not lockable_censoring(result):
            raise ValueError("该策略基础设施删失比例超过 5%，不能作为锁定依据；请重新运行验证")
        # Idempotence prevents minting new selections to repeat the same final test.
        selection_id = hashlib.sha256((run_id + strategy).encode()).hexdigest()[:32]
        path = self.path(selection_id, selection=True)
        if path.exists():
            return self.get(selection_id, selection=True)
        selection = {
            "selection_id": selection_id,
            "validation_run_id": run_id,
            "strategy": strategy,
            "manifest_version": run["manifest_version"],
            "model": run["model"],
            "created_at": now(),
            "config_fingerprint": run["config_fingerprint"],
        }
        atomic_json(path, selection)
        return selection
