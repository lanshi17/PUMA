#!/usr/bin/env python3
"""手工变异测试（本项目无 mutmut / PITest，按 old-coder gauntlet.md 的手工规程）。

被变异的是**本交付物的生产代码**：`pipeline/puma/app.py`、后端 `auth/api/questions`、
Java SDK 的传输层与 multipart。变异体按 SPEC 的场景编号选题，每个变异体都是一类**真实可能写错
的代码**，不是等价变换。

**尖角陷阱**（gauntlet.md 明写）：手写运行器可能报告"杀掉了它根本没执行的变异体"，而这类缺陷
只会**虚高**分数、永远不会以红的形态暴露。本脚本用五重自证防止它：

  1. 变异前断言 `old` 在文件里**唯一出现**，不唯一直接 rc=2，绝不"随便挑一处替换"；
  2. 写盘后**读回文件**，断言变异文本确实在磁盘上、且该文件哈希已改变；
  3. Python 变异体运行前清 `__pycache__` + `-p no:cacheprovider`，避免同尺寸/同秒变异体共用字节码缓存；
  4. 退出码为 0 不算"没杀死"就完事：还要确认输出里**不是编译错误**（编译失败不是行为杀死，记 rc=2）；
  5. 每个变异体还原后逐文件比对 sha256；全部跑完再整体比对一次，并重跑三个套件确认仍全绿。

用法：
    python3 tools/mutants_api_sdk.py [--list] [--check] [--only MUT-ID]
退出码：0 = 全部被杀且还原干净；1 = 有存活；2 = 运行器/环境故障（含编译失败）。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import shutil
import subprocess
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
PY = ROOT / "pipeline" / ".venv" / "bin" / "python"
MVN = shutil.which("mvn") or "mvn"
REPORT = ROOT / "evidence" / "mutation-report.json"

SUITES: dict[str, dict] = {
    "backend": {
        "command": [MVN, "-o", "-B", "-f", "backend/pom.xml", "test"],
        "timeout": 900,
        "label": "mvn -o -B -f backend/pom.xml test",
        "clean": ("backend/target",),
    },
    "sdk": {
        "command": [MVN, "-o", "-B", "-f", "sdk/java/pom.xml", "test"],
        "timeout": 900,
        "label": "mvn -o -B -f sdk/java/pom.xml test",
        "clean": ("sdk/java/target",),
    },
    "python": {
        "command": [str(PY), "-m", "pytest", "pipeline/tests/test_records_paging.py",
                    "-q", "--no-header", "-p", "no:cacheprovider"],
        "timeout": 300,
        "label": "pytest pipeline/tests/test_records_paging.py",
    },
}

def J(*lines: str) -> str:
    """把多行 Java/Python 片段拼成一个字符串（显式拼接，避免隐式字符串拼接）。"""
    return "\n".join(lines)


# (id, suite, 文件, 原文, 变异后, SPEC 场景, 这是哪一类真实错误)
MUTANTS: list[tuple[str, str, str, str, str, str, str]] = [
    # ---------------- Python: /v1/datasets/records 分页（S14）
    ("MUT-PY-1", "python", "pipeline/puma/app.py",
     '"records": rows[offset:offset + limit]', '"records": rows[:limit]',
     "S14", "切片忽略 offset：第 2 页起永远返回第 1 页"),
    ("MUT-PY-2", "python", "pipeline/puma/app.py",
     "offset: int = Query(default=0, ge=0, le=100_000)", "offset: int = Query(default=0, ge=0, le=200_000)",
     "S14", "offset 上界被放宽：文档写的 100000 不再被强制"),
    ("MUT-PY-3", "python", "pipeline/puma/app.py",
     '"total": len(rows)', '"total": len(rows) - offset',
     "S14", "total 随分页变化：翻页时总数会缩水，客户端无法判断是否读完"),
    ("MUT-PY-5", "python", "pipeline/puma/app.py",
     'if split and split not in {"train", "validation", "test", "quarantine", "official_test_unlabeled"}:',
     "if False:",
     "S14", "未知分区校验被删除：bogus split 会静默返回空列表而不是 422"),
    ("MUT-PY-4", "python", "pipeline/puma/app.py",
     "offset: int = Query(default=0, ge=0, le=100_000)", "offset: int = Query(default=0, ge=-100, le=100_000)",
     "S14", "负 offset 被接受：会退化成 Python 的负索引切片"),

    # ---------------- 后端鉴权（S1/S2/S4/F1/F8）
    ("MUT-BE-1", "backend", "backend/src/main/java/org/puma/auth/AuthFilter.java",
     'return !path.startsWith("/api/") || ANONYMOUS_PATHS.contains(path);', "return true;",
     "S1", "过滤器整体失效：所有业务路由变成匿名可访问"),
    ("MUT-BE-2", "backend", "backend/src/main/java/org/puma/auth/AuthFilter.java",
     "if (properties.required()) {", "if (false) {",
     "S1", "required=true 时无令牌也放行（配置开关被忽略）"),
    ("MUT-BE-3", "backend", "backend/src/main/java/org/puma/auth/TokenService.java",
     'if (!MessageDigest.isEqual(sign(parts[0] + "." + parts[1]), presented)) {', "if (false) {",
     "S2", "签名校验被删除：任何篡改令牌都能通过"),
    ("MUT-BE-4", "backend", "backend/src/main/java/org/puma/auth/TokenService.java",
     "                || expiresAt <= nowSeconds\n                || issuedAt > nowSeconds + CLOCK_SKEW_SECONDS) {",
     "                || false\n                || issuedAt > nowSeconds + CLOCK_SKEW_SECONDS) {",
     "S2", "过期校验被删除：过期令牌永久有效"),
    ("MUT-BE-5", "backend", "backend/src/main/java/org/puma/auth/TokenService.java",
     J('|| !properties.policyFingerprint().equals(claims.path("pol").asString(""))',
       '                || !claims.path("sub").isTextual()'),
     J('|| !claims.path("sub").isTextual()'),
     "S4", "策略指纹被忽略：收紧策略后旧令牌仍然有效"),
    ("MUT-BE-6", "backend", "backend/src/main/java/org/puma/auth/TokenService.java",
     "issuedAt > nowSeconds + CLOCK_SKEW_SECONDS", "issuedAt > nowSeconds + 600",
     "S2", "时钟偏移检查被放宽 10 倍：未来签发的令牌被接受"),

    # ---------------- 邮箱策略（S3/F3）
    ("MUT-BE-7", "backend", "backend/src/main/java/org/puma/auth/EmailPolicy.java",
     J("        return studentLabels(domain).stream()",
       "                .anyMatch(label -> properties.studentPrefixes().stream().anyMatch(label::startsWith));"),
     "        return true;",
     "S3", "学生标签要求被删除：任何教育域邮箱都能进（含教师/个人邮箱）"),
    ("MUT-BE-8", "backend", "backend/src/main/java/org/puma/auth/EmailPolicy.java",
     J("        return EDUCATION_LABELS.contains(labels[labels.length - 1])",
       "                || EDUCATION_LABELS.contains(labels[labels.length - 2]);"),
     "        return true;",
     "S3", "教育域要求被删除：商业域名也算合格"),
    ("MUT-BE-9", "backend", "backend/src/main/java/org/puma/auth/EmailPolicy.java",
     "if (email.isEmpty() || email.length() > MAX_EMAIL_LENGTH", "if (email.isEmpty()",
     "S3", "总长度上界被删除：超长地址进入令牌与日志"),

    # ---------------- 请求体上限与历史隔离（S6/S7/S9/F2/F4/F9）
    ("MUT-BE-10", "backend", "backend/src/main/java/org/puma/api/JsonRequestLimitFilter.java",
     "private static final int MAX_JSON_BYTES = 64 * 1024;",
     "private static final int MAX_JSON_BYTES = 64 * 1024 * 1000;",
     "S9", "JSON 体上限放大 1000 倍：匿名调用者可以让服务缓存 60MB"),
    ("MUT-BE-11", "backend", "backend/src/main/java/org/puma/questions/QuestionService.java",
     "offset > 100_000", "offset > 1_000_000",
     "S6", "offset 上界与文档/SDK 的 MAX_OFFSET 不一致"),
    ("MUT-BE-12", "backend", "backend/src/main/java/org/puma/questions/QuestionService.java",
     J("        return repository.findByIdAndOwnerEmail(id, caller.email())",
       "                .map(record -> (JsonNode) mapper.readTree(record.getResponseJson()))",
       "                .orElseThrow(() -> notFound(id));"),
     J("        return repository.findById(id)",
       "                .map(record -> (JsonNode) mapper.readTree(record.getResponseJson()))",
       "                .orElseThrow(() -> notFound(id));"),
     "S7", "按 id 直查而不带 owner：可以读到别人的记录"),
    # ---------------- 独立验证者 D1/D3 的修复护甲（鉴权绕过 + 声明类型）
    ("MUT-BE-15", "backend", "backend/src/main/java/org/puma/auth/TokenService.java",
     '|| !claims.path("exp").isNumber()', "|| false",
     "S2", "exp 退化为 Jackson 的字符串强转：'9999999999' 这类非标准声明被接受"),
    ("MUT-BE-16", "backend", "backend/src/main/java/org/puma/auth/TokenService.java",
     '|| !claims.path("iat").isNumber()', "|| false",
     "S2", "iat 退化为字符串强转：非标准 NumericDate 被接受"),
    ("MUT-BE-17", "backend", "backend/src/main/java/org/puma/auth/TokenService.java",
     "if (character < 0x21 || character > 0x7E || FORBIDDEN_IN_IDENTITY.indexOf(character) >= 0) {",
     "if (false) {",
     "S2", "sub 不再做可打印 ASCII / 禁用字符检查：NBSP、零宽字符、注入型载荷又能当身份（N3/N8）"),
    ("MUT-BE-23", "backend", "backend/src/main/java/org/puma/auth/TokenService.java",
     "if (label.isEmpty() || label.startsWith(\"-\") || label.endsWith(\"-\")) {",
     "if (false) {",
     "S2", "域名标签卫生被删除：a@b..c、a@-b.c 这类形态被当成身份（N8）"),
    ("MUT-BE-24", "backend", "backend/src/main/java/org/puma/auth/TokenService.java",
     "        return true;\n    }",
     "        return domain.indexOf('.') > 0;\n    }",
     "S2", "**收紧**变异（反向）：校验侧多要求「域名含点」→ 那条 `s@localhost` 反向对照必须变红（校验侧比签发侧更窄就是缺陷）"),
    ("MUT-BE-25", "backend", "backend/src/main/java/org/puma/auth/TokenService.java",
     '    private static final String FORBIDDEN_IN_IDENTITY = "<>\\";:,()[]\\\\";', '    private static final String FORBIDDEN_IN_IDENTITY = "<>\\";:,()[]\\\\+";',
     "S2", "**收紧**变异（反向）：校验侧禁用 `+` —— 签发侧明确接受 `zhang+phd@…`，校验侧更窄就是「登录成功、之后全 401」"),
    ("MUT-BE-26", "backend", "backend/src/main/java/org/puma/auth/TokenService.java",
     '    private static final String FORBIDDEN_IN_IDENTITY = "<>\\";:,()[]\\\\";', '    private static final String FORBIDDEN_IN_IDENTITY = "<>\\";:,()[]\\\'";',
     "S2", "**收紧**变异（反向）：校验侧禁用撇号 —— 签发侧接受 `o'brien@…`（N11 点名的语料空洞）"),
    ("MUT-BE-18", "backend", "backend/src/main/java/org/puma/auth/AuthFilter.java",
     "return normalize(UrlPathHelper.defaultInstance.getPathWithinApplication(request));",
     "return normalize(request.getRequestURI());",
     "S1", "D1 回归：用未解码的 URI 判断前缀，%61pi 前缀整段跳过鉴权"),
    ("MUT-BE-22", "backend", "backend/src/main/java/org/puma/auth/TokenService.java",
     "if (!isPlausibleCallerIdentity(subject)",
     "if (subject.isBlank()",
     "S2", "退回 isBlank()：NBSP/零宽字符/非邮箱形态的 sub 又能拿到一个 authenticated 壳身份（N3）"),
    ("MUT-BE-19", "backend", "backend/src/main/java/org/puma/auth/AuthFilter.java",
     "String clean = parameter < 0 ? segment : segment.substring(0, parameter);",
     "String clean = segment;",
     "S1", "不再剥离 `;` 路径参数：/api;x/v1/questions 看起来不像 /api/ 前缀而跳过鉴权，容器却把它映射到私有路由"),
    ("MUT-BE-20", "backend", "backend/src/main/java/org/puma/auth/AuthFilter.java",
     'normalized.setLength(Math.max(0, normalized.lastIndexOf("/")));',
     "normalized.setLength(normalized.length());",
     "S1", "不再解析 `..`：/foo/../api/v1/questions 被当成非 API 路径放行"),
    ("MUT-BE-21", "backend", "backend/src/main/java/org/puma/auth/AuthFilter.java",
     'if (clean.isEmpty() || ".".equals(clean)) {',
     'if (".".equals(clean)) {',
     "S1", "不再折叠重复斜杠：//api//v1//questions 跳过鉴权，容器却把它映射到私有路由"),
    ("MUT-BE-14", "backend", "backend/src/main/java/org/puma/api/PumaController.java",
     "split != null && !SPLITS.contains(split)", "split != null && false",
     "S14", "公开 API 不再校验 split：未知分区被转发到上游（400 变 200/502）"),
    ("MUT-BE-13", "backend", "backend/src/main/java/org/puma/questions/QuestionService.java",
     "new HistoryPage(items, repository.countByOwnerEmail(caller.email()), limit, offset)",
     "new HistoryPage(items, repository.count(), limit, offset)",
     "S6", "total 变成全局计数：泄漏他人记录数量"),

    # ---------------- 令牌吊销（SPEC C：S15-S19 / F13-F15）
    ("MUT-BE-27", "backend", "backend/src/main/java/org/puma/auth/RevocationStore.java",
     "        return repository.existsById(jti);",
     "        return false;",
     "S15", "吊销表被无视：已吊销的令牌继续可用"),
    ("MUT-BE-28", "backend", "backend/src/main/java/org/puma/auth/RevocationStore.java",
     J("        if (repository.existsById(jti)) {",
       "            return 0;",
       "        }"),
     J("        if (false) {",
       "            return 0;",
       "        }"),
     "S18", "重复吊销不再幂等：同一 jti 会被重复写入并把计数报成 1"),
    ("MUT-BE-29", "backend", "backend/src/main/java/org/puma/auth/RevocationStore.java",
     "        for (IssuedToken outstanding : ledger.liveFor(subject, now)) {",
     "        for (IssuedToken outstanding : java.util.List.<IssuedToken>of()) {",
     "S16", "mailbox 范围吊销变成空操作：'到处登出'只返回 0 而令牌都还活着"),
    ("MUT-BE-30", "backend", "backend/src/main/java/org/puma/auth/RevocationStore.java",
     "        return (int) repository.deleteByExpiresAtBefore(now);",
     "        return 0;",
     "S18", "过期清理被关掉：吊销表无界增长（F15 回归）"),
    ("MUT-BE-31", "backend", "backend/src/main/java/org/puma/auth/TokenService.java",
     J('                || !claims.path("jti").isTextual()',
       "                || jti.isBlank()",
       "                || jti.length() > 64"),
     J("                || false",
       "                || false",
       "                || false"),
     "S19", "jti 不再必需：无法被吊销的令牌反而被接受"),
    ("MUT-BE-42", "backend", "backend/src/main/java/org/puma/auth/TokenService.java",
     J("        if (revocations.enabled()) {",
       "            // Outstanding tokens are only worth tracking when they can be revoked (SPEC F14).",
       "            ledger.record(jti, email, now, expiresAt);",
       "        }"),
     J("        if (false) {",
       "            ledger.record(jti, email, now, expiresAt);",
       "        }"),
     "S16", "签发的令牌不进账本：scope=mailbox 找不到任何可吊销的令牌"),

    # ---------------- 邮箱归属验证（SPEC D：S20-S26 / F16-F22）
    ("MUT-BE-32", "backend", "backend/src/main/java/org/puma/auth/ChallengeService.java",
     "            challenge.setAttempts(challenge.getAttempts() + 1);",
     "            challenge.setAttempts(0);",
     "S21", "失败尝试不再计数：6 位码可以无限猜（修复前的事务回滚缺陷就是这个形状）"),
    ("MUT-BE-33", "backend", "backend/src/main/java/org/puma/auth/ChallengeService.java",
     "                challenge.setConsumedAt(now);",
     "                challenge.setConsumedAt(null);",
     "S22", "成功兑换后不标记已用：同一枚码可以反复换令牌"),
    ("MUT-BE-34", "backend", "backend/src/main/java/org/puma/auth/ChallengeService.java",
     J("            if (MessageDigest.isEqual(",
       "                    digest(challenge.getSalt(), code).getBytes(StandardCharsets.UTF_8),",
       "                    challenge.getCodeHash().getBytes(StandardCharsets.UTF_8))) {"),
     "            if (true) {",
     "S21", "不再比对摘要：任意 6 位码都能换到令牌"),
    ("MUT-BE-35", "backend", "backend/src/main/java/org/puma/auth/ChallengeService.java",
     "        if (recent >= Math.max(1, properties.getMaxChallengesPerWindow())) {",
     "        if (false) {",
     "S21", "签发限流被删除：可以无限轰炸一个邮箱"),
    ("MUT-BE-36", "backend", "backend/src/main/java/org/puma/auth/ChallengeService.java",
     J("        } catch (RuntimeException failure) {",
       "            // Not delivered ⇒ not usable: a code nobody received must not stay valid (F19).",
       "            repository.delete(challenge);",
       "            throw failure;",
       "        }"),
     J("        } catch (RuntimeException failure) {",
       "            repository.delete(challenge);",
       "            return new Issued(email, expiresAt);",
       "        }"),
     "S24", "投递失败被吞掉：接口报 202“已发送”，实际邮件根本没出去（F19 的真实危险形态）"),
    ("MUT-BE-43", "backend", "backend/src/main/java/org/puma/auth/ChallengeService.java",
     '        String code = String.format("%06d", RANDOM.nextInt(CODE_BOUND));',
     '        String code = String.format("%06d", 123456);',
     "S20", "验证码变成固定常量：知道这个常量的人可以冒充任意邮箱"),

    # ---------------- 手写 SMTP 客户端与吊销端点（S27/S28/F21）
    ("MUT-BE-37", "backend", "backend/src/main/java/org/puma/auth/SmtpMailSender.java",
     "            if (startTls) {",
     "            if (false) {",
     "S27", "请求了 STARTTLS 却静默按明文投递（把传输安全降级成摆设）"),
    ("MUT-BE-38", "backend", "backend/src/main/java/org/puma/auth/SmtpMailSender.java",
     "        if (!username.isEmpty()) {",
     "        if (false) {",
     "S27", "配置了凭据却从不认证：需要 AUTH 的服务器上静默失败/被拒"),
    ("MUT-BE-39", "backend", "backend/src/main/java/org/puma/auth/AuthController.java",
     '        if (!"token".equals(scope) && !"mailbox".equals(scope)) {',
     "        if (false) {",
     "S18", "未知 scope 不再被拒：客户端打错字也会“成功”，但语义不是它要求的那个"),
    ("MUT-BE-40", "backend", "backend/src/main/java/org/puma/auth/AuthController.java",
     J("        if (!caller.authenticated()) {",
       "            throw TokenService.unauthorized();",
       "        }"),
     J("        if (false) {",
       "            throw TokenService.unauthorized();",
       "        }"),
     "S15", "匿名调用者也能调吊销端点（身份退化成 anonymous@local）"),
    ("MUT-BE-41", "backend", "backend/src/main/java/org/puma/auth/AuthFilter.java",
     'Set.of("/api/v1/health", "/api/v1/auth/token", "/api/v1/auth/policy", "/api/v1/auth/challenge");',
     'Set.of("/api/v1/health", "/api/v1/auth/token", "/api/v1/auth/policy");',
     "S20", "challenge 从匿名名单移除：没有令牌的人拿不到验证码，归属流程整体不可用"),

    # ---------------- Java SDK（S11/S12/S13/F6/F7）
    ("MUT-SDK-1", "sdk", "sdk/java/src/main/java/org/puma/sdk/HttpTransport.java",
     "boolean retryable = idempotent && (status == 429 || status >= 500);",
     "boolean retryable = (idempotent && status >= 500) || status == 429;",
     "S11", "POST 在 5xx 后被重试：同一个问题可能被提交两次"),
    ("MUT-SDK-2", "sdk", "sdk/java/src/main/java/org/puma/sdk/TokenManager.java",
     J("            current = cached;",
       "            if (current != null && current.usable(Instant.now())) {",
       "                return current.token();",
       "            }"),
     J("            current = cached;",
       "            if (false) {",
       "                return current.token();",
       "            }"),
     "S12", "双重检查锁的内层复查被删除：并发时每个线程各拉一次令牌"),
    ("MUT-SDK-3", "sdk", "sdk/java/src/main/java/org/puma/sdk/MultipartBody.java",
     r'        return value == null ? "" : value.replaceAll("[\\r\\n\"\\\\]", "_");',
     r'        return value == null ? "" : value;',
     "S13", "multipart 头不再转义：文件名可注入额外 header/part"),
    ("MUT-SDK-4", "sdk", "sdk/java/src/main/java/org/puma/sdk/HttpTransport.java",
     "if (status == 401 && attempt == 1 && !anonymous && tokenInvalidator != null) {",
     "if (status == 401 && !anonymous && tokenInvalidator != null) {",
     "S13", "401 每次都重取令牌：持续 401 时把令牌端点打满"),
    ("MUT-SDK-5", "sdk", "sdk/java/src/main/java/org/puma/sdk/PumaClient.java",
     J("        try {",
       "            return mapper.treeToValue(node, type);",
       "        } catch (RuntimeException exception) {",
       "            throw new PumaTransportException(",
       '                    "The PUMA backend returned a response that does not match the documented schema", exception);',
       "        }"),
     "        return mapper.treeToValue(node, type);",
     "S13", "解码失败不再包装：泄漏 Jackson 异常类型（R2 修复的回归位）"),
    ("MUT-SDK-7", "sdk", "sdk/java/src/main/java/org/puma/sdk/HttpTransport.java",
     "boolean retryable = idempotent && (status == 429 || status >= 500);",
     "boolean retryable = status == 429 || (idempotent && status >= 500);",
     "S11", "D6 回归：POST 在 429 上被自动重发，同一道题可能提交两次"),
    ("MUT-SDK-6", "sdk", "sdk/java/src/main/java/org/puma/sdk/HttpTransport.java",
     "detail.length() > 500", "detail.length() > 5_000",
     "S13", "上游原文的截断阈值被放宽：不可信文本大段进入异常消息"),
    ("MUT-SDK-8", "sdk", "sdk/java/src/main/java/org/puma/sdk/HttpTransport.java",
     '    private static final Set<String> ANONYMOUS_PATHS = Set.of(TOKEN_PATH, "/api/v1/auth/challenge");',
     "    private static final Set<String> ANONYMOUS_PATHS = Set.of(TOKEN_PATH);",
     "S20", "challenge 被当成需要认证的调用：手里那枚坏令牌会把'取验证码'整条路堵死"),
    ("MUT-SDK-9", "sdk", "sdk/java/src/main/java/org/puma/sdk/PumaClient.java",
     "            tokens.invalidate();",
     "            // 缓存不失效",
     "S15", "吊销后 SDK 继续用死令牌：下一次调用必然 401"),
    ("MUT-SDK-10", "sdk", "sdk/java/src/main/java/org/puma/sdk/PumaClient.java",
     "            accessCode.set(null);",
     "            // 一次性码继续留着",
     "S22", "mailbox 吊销后仍保留已消费的一次性码：下一次续期必然 401"),

    # ---------------- 启动配置自述（第 6 轮 R6F 保留项：键名拼错不该静默）
    ("MUT-BE-59", "backend", "backend/src/main/java/org/puma/auth/AuthConfigReport.java",
     'return value.isBlank() ? "(empty)" : "(set)";', "return value;",
     "S25", "日志脱敏分支被删：JWT 签名密钥与 SMTP 密码明文进启动日志"),
    ("MUT-BE-60", "backend", "backend/src/main/java/org/puma/auth/AuthConfigReport.java",
     "return name.toLowerCase(Locale.ROOT).replace('_', '.').startsWith(PREFIX);",
     "return name.toLowerCase(Locale.ROOT).startsWith(PREFIX);",
     "S25", "环境变量拼写（大写下划线）不再算本命名空间：拼错的键又变回静默"),
    ("MUT-BE-61", "backend", "backend/src/main/java/org/puma/auth/AuthConfigReport.java",
     "return value.isBlank() ? \"(empty)\" : escapeControlCharacters(value);",
     "return value.isBlank() ? \"(empty)\" : value;",
     "S25", "控制字符不再转义（R7 边界 B）：值里的换行可以把一行日志劈成两行、伪造整行文本"),
]


def sha256_of(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def clear_caches() -> None:
    for pattern in ("pipeline/puma/__pycache__", "pipeline/tests/__pycache__", "tools/__pycache__"):
        directory = ROOT / pattern
        if directory.exists():
            shutil.rmtree(directory, ignore_errors=True)


def run_suite(name: str) -> tuple[int, str, float]:
    spec = SUITES[name]
    started = time.time()
    clear_caches()
    # 陈旧 class 会让结果假红也**假绿**（独立验证者 N5 实测：同一份源码 51/1、51/3 与 51/0）。
    # 离线环境里 `mvn clean` 不可用（clean 插件未缓存），所以直接删掉 target 目录强制全量重编译。
    for directory in spec.get("clean", ()):
        shutil.rmtree(ROOT / directory, ignore_errors=True)
    completed = subprocess.run(
        spec["command"], cwd=ROOT, capture_output=True, text=True,
        timeout=spec["timeout"], check=False,
    )
    return completed.returncode, completed.stdout + completed.stderr, time.time() - started


def failing_tests(output: str) -> list[str]:
    names: list[str] = []
    for line in output.splitlines():
        if line.startswith("FAILED "):
            names.append(line.split(" ")[1])
        elif line.startswith("[ERROR]   ") and ":" in line:
            names.append(line.strip()[len("[ERROR]   "):].split(":")[0])
    return names[:4]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--check", action="store_true", help="只做唯一性预检，不跑套件")
    parser.add_argument("--only", action="append", default=None)
    args = parser.parse_args()

    selected = [m for m in MUTANTS if not args.only or m[0] in args.only]
    if args.list:
        for mutant in MUTANTS:
            print(f"{mutant[0]:<12} {mutant[1]:<8} {mutant[5]:<5} {mutant[3][:60]!r}")
        print(f"共 {len(MUTANTS)} 个变异体")
        return 0
    if not selected:
        print("没有匹配的变异体", file=sys.stderr)
        return 2

    originals: dict[str, str] = {}
    original_hashes: dict[str, str] = {}
    for mutant in selected:
        path = ROOT / mutant[2]
        if mutant[2] not in originals:
            if not path.is_file():
                print(f"检查器故障：目标文件不存在 {mutant[2]}", file=sys.stderr)
                return 2
            originals[mutant[2]] = path.read_text(encoding="utf-8")
            original_hashes[mutant[2]] = sha256_of(path)

    for mutant in selected:
        occurrences = originals[mutant[2]].count(mutant[3])
        if occurrences != 1:
            print(f"❌ 变异体 {mutant[0]} 的原文在 {mutant[2]} 出现 {occurrences} 次（须为 1），拒绝运行",
                  file=sys.stderr)
            return 2
    print(f"唯一性预检通过：{len(selected)} 个变异体，涉及 {len(originals)} 个文件")
    if args.check:
        return 0

    results: list[dict] = []
    killed = 0
    invalid = 0
    for mutant in selected:
        identifier, suite, relative, old, new, scenario, why = mutant
        path = ROOT / relative
        original = originals[relative]
        mutated = original.replace(old, new, 1)
        if mutated == original:
            print(f"❌ {identifier} 替换后文本未变 —— 运行器失效", file=sys.stderr)
            return 2
        path.write_text(mutated, encoding="utf-8")

        on_disk = path.read_text(encoding="utf-8")
        if new.split("\n")[-1] not in on_disk or sha256_of(path) == original_hashes[relative]:
            path.write_text(original, encoding="utf-8")
            print(f"❌ {identifier} 未落盘 —— 运行器失效", file=sys.stderr)
            return 2

        code, output, elapsed = run_suite(suite)
        compile_error = "COMPILATION ERROR" in output
        restored = False
        path.write_text(original, encoding="utf-8")
        if sha256_of(path) == original_hashes[relative]:
            restored = True
        if not restored:
            print(f"❌ {identifier} 还原失败：{relative}", file=sys.stderr)
            return 2

        failures = failing_tests(output)
        if compile_error:
            verdict = "invalid"
            invalid += 1
        elif code != 0:
            verdict = "killed"
            killed += 1
        else:
            verdict = "survived"
        mark = {"killed": "✅ 杀死", "survived": "🔴 存活", "invalid": "⚠️ 编译失败"}[verdict]
        detail = f"  例: {', '.join(failures)}" if failures else ""
        print(f"{identifier:<12} {mark}  [{scenario}] {why}{detail}  ({elapsed:.1f}s)")
        results.append({
            "id": identifier, "suite": suite, "file": relative, "scenario": scenario,
            "bug": why, "verdict": verdict, "exit_code": code,
            "failing_tests": failures, "seconds": round(elapsed, 1), "restored": restored,
        })

    # 整体还原自证 + 套件仍绿
    for relative, digest in original_hashes.items():
        if sha256_of(ROOT / relative) != digest:
            print(f"❌ 收尾检查：{relative} 与变异前不一致", file=sys.stderr)
            return 2
    print("\n还原自证：全部目标文件 sha256 与变异前一致 ✅")
    green: dict[str, bool] = {}
    for suite in sorted({m[1] for m in selected}):
        code, output, _ = run_suite(suite)
        green[suite] = code == 0
        print(f"还原后 {suite} 套件（{SUITES[suite]['label']}）：{'✅ 全过' if code == 0 else '❌ 仍失败'}")

    survivors = [entry["id"] for entry in results if entry["verdict"] == "survived"]
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps({
        "total": len(selected), "killed": killed, "survived": survivors, "invalid": invalid,
        "suites": SUITES, "mutants": results,
    }, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"\n手工变异：{killed}/{len(selected)} 杀死，{len(survivors)} 存活，{invalid} 编译失败")
    print(f"报告：{REPORT.relative_to(ROOT)}")
    if survivors:
        print("存活：")
        for survivor in survivors:
            print(f"  · {survivor}")
    if invalid or not all(green.values()):
        return 2
    return 0 if killed == len(selected) else 1


if __name__ == "__main__":
    sys.exit(main())
