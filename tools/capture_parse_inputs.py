#!/usr/bin/env python3
"""从平台抓一次真实运行的 pumaParse 输入，落成夹具。

平台的引用包装形态是这个 bug 的唯一可靠证据源，所以夹具必须来自真实运行，
不能手写。跑一次抓一次。

用法：先导出凭据（本机可从 gitignored 的 .env 读），再跑：

    set -a; . ./.env; set +a          # 或直接 export PUMA_PARSE_INPUTS_KEY=...
    python3 tools/capture_parse_inputs.py --app <appId> [--question "..."]

凭据**不再硬编码在源码里**；缺失时退出码 2（fail-closed）。
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import ssl
import sys
import time
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
# 凭据只从环境变量读：源码里不留密钥，缺失就 fail-closed（宁可报错也不要静默用错 key）。
# 本机把值放在 .env（gitignored）里，例如：PUMA_PARSE_INPUTS_KEY=...
KEY = os.environ.get("PUMA_PARSE_INPUTS_KEY", "")
BASE = "https://fastgpt.sangfor.com.cn:18443/api"
CTX = ssl.create_default_context(); CTX.check_hostname = False; CTX.verify_mode = ssl.CERT_NONE


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--app", required=True)
    ap.add_argument("--question", default="胎儿一侧脑室有点宽正常吗")
    ap.add_argument("--out", default="spec/fixtures/pumaParse_runtime.json")
    a = ap.parse_args()
    if not KEY:
        print("缺少 PUMA_PARSE_INPUTS_KEY：请把它放进环境变量（本机可写进 gitignored 的 .env）", file=sys.stderr)
        return 2
    body = json.dumps({"appId": a.app, "chatId": f"cap-{int(time.time()*1000)}",
                       "stream": False, "detail": True,
                       "messages": [{"role": "user", "content": a.question}]}).encode()
    req = urllib.request.Request(BASE + "/v1/chat/completions", data=body,
                                headers={"Authorization": f"Bearer {KEY}",
                                         "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=400, context=CTX) as r:
        d = json.loads(r.read().decode())
    out = {"provenance": f"平台 appId {a.app} 的一次真实运行，节点 pumaParse 的 customInputs/customOutputs",
           "question": a.question, "inputs": {}, "outputs": {}}
    for x in d.get("responseData", []):
        if x.get("nodeId") != "pumaParse":
            continue
        out["inputs"] = x.get("customInputs") or {}
        out["outputs"] = x.get("customOutputs") or {}
    if not out["inputs"]:
        print("❌ 未取到 pumaParse 的输入")
        return 1
    p = ROOT / a.out
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"已写 {p.relative_to(ROOT)}")
    print(f"  已知证据 id : {[e.split('\"')[3] for e in [out['inputs'].get('evidence_json','')]][:1]}")
    print(f"  cited_evidence 当前值: {out['outputs'].get('cited_evidence')!r}")
    print(f"  limitations   当前值: {(out['outputs'].get('limitations') or '')[:80]!r}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
