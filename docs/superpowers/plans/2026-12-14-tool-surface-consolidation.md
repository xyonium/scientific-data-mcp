# 工具面收敛（33→29）Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use subagent-driven-development (recommended) or executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 将 MCP 工具面从 31（配 key 33）收敛至 27（配 key 29），合并 `compound`/`enzyme`/`drug`、统一受影响家族前缀、修掉 openFDA `+OR+` URL 编码 bug，并同步测试、live smoke 与文档。
**Architecture:** 保持 `providers/` 取数与归一化层不变（仅修 `OpenFdaProvider.search` URL 拼接），在 `tools/{chemistry,chem_sources,enzymes,clinical}.py` 中合并调度器并维持 `guarded_tool` 兜底与真实上游 `source` 标注。直接在当前工作区既有 0.21.0 改动上增量实施，不 reset HEAD。
**Tech Stack:** Python 3.12, FastMCP (`mcp[cli]>=1.27,<2`), httpx, pytest, pytest-asyncio, respx, ruff, hatch-vcs
**Spec:** docs/superpowers/specs/2026-12-14-tool-surface-consolidation-design.md

## Global Constraints
- 反幻觉与永不抛异常：只返回上游真实字段，缺失字段省略、不推断补全；任何失败返回 `{"error", "source"}`，由 `guarded_tool` 兜底（不捕 `CancelledError`）。
- 空结果是正常答案：未命中统一返回 `count: 0` 与 `items: []`（含 `compound` 三个 source），不返回 error。
- `source` 语义：正常返回与 `provider_error_payload` 的 `source` 必须是真实上游（`pubchem|chebi|kegg|rhea|mcsa|sabio|openfda|dailymed`）；`guarded_tool` 静态 `source` 用家族标签（`compound`/`enzyme`/`drug`），仅在适配器 bug 兜底时出现。
- docstring 纪律：docstring 是 LLM 唯一说明书，每个参数的生效条件与反幻觉声明必须写清。
- 版本只来自 git tag（hatch-vcs），永不手写 version；直接基于当前工作区未提交改动继续修改，不 reset。

## Review Focus
1. `compound` 捕获 PubChem `NotFound` 转 `count: 0` 时，切勿误吞 `UpstreamDrift`/429/5xx 导致漂移或限流被伪装成空结果。
2. `drug` 的 `auto` fallback 必须仅在 openFDA 成功且 `total == 0` 时触发，若在 429/5xx/`UpstreamDrift` 时回退 DailyMed 会掩盖 `suspect_drift`。
3. 合并工具内部调用 `provider_error_payload(exc, source)` 时必须传入实际命中的上游名，避免错用家族标签。
4. 新工具 docstring 若漏写参数生效条件（`limit` 对 pubchem 忽略、`page` 仅 kinetics 生效、`skip` 仅 openFDA 支持）会诱发模型静默传参错误。
5. 跨 README/AGENTS/`docs/memory/` 残留旧工具名，或 `scripts/live_smoke.py` 未真正校验 `expect` 导致 openFDA 0 条静默 PASS。

---

### Task 1: 修复 openFDA provider 的 `+` URL 编码

**Files:**
- Modify: `src/scientific_data_mcp/providers/openfda.py:26-36`
- Test: `tests/test_openfda.py:34-107`

**Interfaces:**
- Consumes: `PoliteClient.get_response(url: str, *, params: dict | None = None, allow_status: tuple[int, ...] = ()) -> httpx.Response`
- Produces: `OpenFdaProvider.search(self, endpoint: str, query: str, limit: int = 3, skip: int = 0) -> dict`

- [ ] **Step 1: 写失败测试（断言出站 URL 含字面 `+OR+` 且非 `%2B`）**
在 `tests/test_openfda.py` 新增：
```python
@respx.mock
async def test_search_preserves_literal_plus_or(provider):
    route = respx.get(url__regex=rf"{BASE}/drug/label\.json\?.*").mock(
        return_value=httpx.Response(200, json={"results": [{"id": "1"}], "meta": {"results": {"total": 39}}})
    )
    page = await provider.search("drug/label", 'openfda.brand_name:"advil"+OR+openfda.generic_name:"advil"', 3, 0)
    raw_url = str(route.calls.last.request.url)
    assert "+OR+" in raw_url and "%2B" not in raw_url and page["total"] == 39
```
- [ ] **Step 2: 跑测试确认失败**
运行 `pytest tests/test_openfda.py::test_search_preserves_literal_plus_or -q`。预期：FAILED，`assert "+OR+" in raw_url` 失败（httpx 将 `+` 编码为 `%2B`）。
- [ ] **Step 3: 实现 `OpenFdaProvider.search` 手动拼 query string**
修改 `src/scientific_data_mcp/providers/openfda.py:26-36`，用 `urllib.parse.quote(query, safe="+:")` 拼完整 `url`（含 `limit`/`skip` 与可选 `api_key`），调用 `self.http.get_response(url, allow_status=(404,))` 且 `params=None`：
```python
async def search(self, endpoint: str, query: str, limit: int = 3, skip: int = 0) -> dict: ...
```
- [ ] **Step 4: 跑测试确认通过**
运行 `pytest tests/test_openfda.py -q`。预期：全部 PASSED（含 `test_api_key_is_sent_when_configured`）。
- [ ] **Step 5: 提交**
```bash
git add src/scientific_data_mcp/providers/openfda.py tests/test_openfda.py
git commit -m "fix(openfda): preserve literal +OR+ in search query URL"
```

---

### Task 2: `compound` 合并与 `compound_similar`、`compound_map` 改名

**Files:**
- Modify: `src/scientific_data_mcp/tools/chemistry.py:21-95,195-199`
- Modify: `src/scientific_data_mcp/tools/chem_sources.py:19-25,96-160,225-261`
- Test: `tests/test_tools_chemistry.py:44-122`, `tests/test_compound_lookup.py:1-80`, `tests/test_unichem.py:80-89`

**Interfaces:**
- Consumes: `PubChemProvider.{compound,similar_cids}`, `ChebiProvider.{term,search}`, `KeggProvider.compound`, `UniChemProvider.map_inchikey`。注意 provider 的取值位置要跟着搬：`chebi`/`kegg` 现在只在 `chem_sources.register` 里取，`compound` 挪到 `chemistry.py` 后，`chemistry.register` 必须自己 `service.providers["chebi"]` / `["kegg"]`，同时从 `chem_sources.register` 删掉这两个绑定（以及 `dailymed` 之后的死引用）。
- Produces:
  - `compound(identifier: str, source: str = "pubchem", id_type: str = "name", properties: list[str] | None = None, limit: int = 5) -> dict`（`tools/chemistry.py`，`guarded_tool(..., name="compound", source="compound")`）
  - `compound_similar(smiles: str, threshold: int = 90, max_records: int = 20) -> dict`（`tools/chemistry.py`）
  - `compound_map(inchikey: str, limit: int = 20) -> dict`（`tools/chem_sources.py`）

- [ ] **Step 1: 写失败测试（合并形态、未命中 `count: 0`、参数校验、改名）**
更新 `tests/test_tools_chemistry.py`、`tests/test_compound_lookup.py`（改从 `tools.chemistry.register` 取 `compound`）与 `tests/test_unichem.py`（改调 `compound_map`）：
```python
@respx.mock
async def test_compound_pubchem_envelope_and_miss(tools):
    _mock_compound()
    res = await tools["compound"]("aspirin")
    assert res["source"] == "pubchem" and res["count"] == 1 and "record" not in res
    assert res["items"][0]["cid"] == 2244
    respx.get(f"{PUBCHEM}/compound/name/nope/cids/JSON").mock(return_value=httpx.Response(404))
    assert await tools["compound"]("nope") == {"source": "pubchem", "count": 0, "total": 0, "items": []}

async def test_compound_param_validation(tools):
    assert "pubchem" in (await tools["compound"]("aspirin", source="chebi", id_type="cid"))["hint"]
    assert "pubchem" in (await tools["compound"]("aspirin", source="kegg", properties=["XLogP"]))["hint"]
    assert "1-10" in (await tools["compound"]("aspirin", source="chebi", limit=11))["error"]
    assert "invalid source" in (await tools["compound"]("aspirin", source="nope"))["error"]
```
并将 `test_chem_similar_compounds_*` 改调 `tools["compound_similar"]`，`test_unichem.py` 改调 `tools["compound_map"]`。
- [ ] **Step 2: 跑测试确认失败**
运行 `pytest tests/test_tools_chemistry.py tests/test_compound_lookup.py tests/test_unichem.py -q`。预期：FAILED，`KeyError: 'compound'` / `'compound_similar'` / `'compound_map'`。
- [ ] **Step 3: 实现 `compound`、`compound_similar`、`compound_map`**
在 `tools/chemistry.py` 注册 `compound`（`guarded_tool(..., name="compound", source="compound")`），顶部补 `from ..errors import NotFound, ProviderError, tool_error`：
  - 三分支：`pubchem` 走 `pubchem.compound(identifier, id_type, properties)`，`chebi`（`term`/`search`）、`kegg`（`compound`）走现有逻辑。
  - 只捕 `NotFound` 转 `{"source": <真实源>, "count": 0, "total": 0, "items": []}`；`ProviderError`（含 `UpstreamDrift`/限流/5xx）照常走 `provider_error_payload(exc, <真实源>)`，**不得**吞成空结果。
  - 校验顺序：`source` 白名单 → `id_type`（仅 pubchem，其余 source 非默认值报错并 hint `pubchem`）→ `properties`（仅 pubchem）→ `limit`（仅 chebi/kegg，1–10）。
  - 返回统一 envelope，pubchem 的 record 放进 `items[0]`，不再有 `record` 键。
  同时在 `tools/chem_sources.py` 删掉 `compound_lookup` 与 `chebi`/`kegg` 绑定、把 `unichem_map` 改名 `compound_map`；`chemistry.py` 里 `chem_similar_compounds` 改名 `compound_similar`（逻辑不动）。
- [ ] **Step 4: 跑测试确认通过**
运行 `pytest tests/test_tools_chemistry.py tests/test_compound_lookup.py tests/test_unichem.py -q`。预期：全部 PASSED。
- [ ] **Step 5: 提交**
```bash
git add src/scientific_data_mcp/tools/chemistry.py src/scientific_data_mcp/tools/chem_sources.py \
        tests/test_tools_chemistry.py tests/test_compound_lookup.py tests/test_unichem.py
git commit -m "feat(tools): merge compound tool and rename compound_similar/compound_map"
```

---

### Task 3: `enzyme` 合并与 `enzyme_brenda` 改名

**Files:**
- Modify: `src/scientific_data_mcp/tools/enzymes.py:16-240`
- Test: `tests/test_rhea.py:79-87`, `tests/test_mcsa.py:98-108`, `tests/test_sabio.py:103-113`, `tests/test_brenda.py:88-105`

**Interfaces:**
- Consumes: `RheaProvider.search`, `McsaProvider.entries`, `SabioProvider.kinetics`, `BrendaProvider.query`
- Produces:
  - `enzyme(query: str, aspect: str = "reactions", limit: int = 10, page: int = 1) -> dict`（`guarded_tool(..., name="enzyme", source="enzyme")`）
  - `enzyme_brenda(enzyme: str, kind: str = "km", organism: str = "", limit: int = 20) -> dict`（key-gated）

- [ ] **Step 1: 写失败测试（三 aspect、M-CSA 严格 UniProt 正则、limit 上限、page 仅 kinetics、brenda 改名）**
更新 `tests/test_rhea.py`、`tests/test_mcsa.py`、`tests/test_sabio.py` 改调 `tools["enzyme"]`（各文件的 `BASE`/`PAYLOAD`/`tools` fixture 已存在，直接复用），更新 `tests/test_brenda.py` 改调 `tools["enzyme_brenda"]`（无凭据时断言 `"enzyme" in registered and "enzyme_brenda" not in registered`），并在 `tests/test_mcsa.py` 新增：
```python
@respx.mock
async def test_enzyme_mechanism_query_dispatch_and_limits(tools):
    route = respx.get(f"{BASE}/api/entries/").mock(return_value=httpx.Response(200, json=PAYLOAD))
    res = await tools["enzyme"]("p00334", aspect="mechanism", limit=1, page=3)
    assert res["source"] == "mcsa" and res["aspect"] == "mechanism"
    assert route.calls.last.request.url.params["entries.proteins.sequences.uniprot_ids"] == "P00334"
    assert "M-CSA" in (await tools["enzyme"]("ASPIRIN", aspect="mechanism"))["hint"]
    assert "20" in (await tools["enzyme"]("1.1.1.1", aspect="mechanism", limit=21))["error"]
    assert "invalid aspect" in (await tools["enzyme"]("1.1.1.1", aspect="nope"))["error"]
```
在 `tests/test_sabio.py` 断言 `res["aspect"] == "kinetics"`、`res["next_page"] == 2` 及 `limit=51` 报含 `50` 的错误。
- [ ] **Step 2: 跑测试确认失败**
运行 `pytest tests/test_rhea.py tests/test_mcsa.py tests/test_sabio.py tests/test_brenda.py -q`。预期：FAILED，`KeyError: 'enzyme'` / `'enzyme_brenda'`。
- [ ] **Step 3: 实现 `enzyme` 与 `enzyme_brenda`**
修改 `src/scientific_data_mcp/tools/enzymes.py`：`_UNIPROT` 改为 `^(?:[OPQ][0-9][A-Z0-9]{3}[0-9]|[A-NR-Z][0-9](?:[A-Z][A-Z0-9]{2}[0-9]){1,2})$`；合并三工具为 `enzyme(query, aspect="reactions", limit=10, page=1)`（`mechanism` 按 EC → `^[0-9]+$` → `_UNIPROT` 判别，否则带 hint 报错；`limit` 上限 reactions/kinetics=50、mechanism=20；非 kinetics 忽略 `page`；返回体加 `"aspect"`）；`brenda` 改名 `enzyme_brenda`。
- [ ] **Step 4: 跑测试确认通过**
运行 `pytest tests/test_rhea.py tests/test_mcsa.py tests/test_sabio.py tests/test_brenda.py -q`。预期：全部 PASSED。
- [ ] **Step 5: 提交**
```bash
git add src/scientific_data_mcp/tools/enzymes.py tests/test_rhea.py tests/test_mcsa.py tests/test_sabio.py tests/test_brenda.py
git commit -m "feat(tools): merge enzyme tool and rename enzyme_brenda"
```

---

### Task 4: `drug` 合并（openFDA + DailyMed 及 fallback 规则）

**Files:**
- Modify: `src/scientific_data_mcp/tools/clinical.py:18-68,113`（`clinical.register` 需要新增 `dailymed = service.providers["dailymed"]`）
- Modify: `src/scientific_data_mcp/tools/chem_sources.py:18-59,255-261`（删 `dailymed` 工具与绑定）
- Test: `tests/test_openfda.py:25-32,83-96`, `tests/test_dailymed.py:12-14,37-44,72-92`

**Interfaces:**
- Consumes: `OpenFdaProvider.search`, `DailyMedProvider.search`
- Produces: `drug(query: str, aspect: str = "label", source: str = "auto", limit: int = 3, skip: int = 0) -> dict`（`tools/clinical.py`，`guarded_tool(..., name="drug", source="drug")`）

- [ ] **Step 1: 写失败测试（aspect/source 矩阵、药名 OR 构造、fallback 四条件与不回退条件）**
更新 `tests/test_openfda.py` 与 `tests/test_dailymed.py`（`tools` fixture 改用 `tools.clinical.register`），新增：
```python
@respx.mock
async def test_drug_auto_fallback_and_guards(tools):
    respx.get(url__regex=rf"{BASE}/drug/label\.json\?.*").mock(
        return_value=httpx.Response(404, json={"error": {"code": "NOT_FOUND"}})
    )
    respx.get("https://dailymed.nlm.nih.gov/dailymed/services/v2/spls.json").mock(
        return_value=httpx.Response(200, json={"data": [{"setid": "s1", "title": "X"}], "metadata": {"total_elements": 1}})
    )
    hit = await tools["drug"]("advil")
    assert hit["source"] == "dailymed" and hit["fallback_from"] == "openfda" and hit["count"] == 1
    assert "fallback_from" not in (await tools["drug"]('openfda.brand_name:"zzzz"'))
    assert "fallback_from" not in (await tools["drug"]("advil", skip=3))
    assert "DailyMed" in (await tools["drug"]("x", aspect="adverse_event", source="dailymed"))["hint"]
    assert "DailyMed" in (await tools["drug"]("a:b", source="dailymed"))["hint"]
    assert "DailyMed" in (await tools["drug"]("advil", source="dailymed", skip=1))["hint"]

@respx.mock
async def test_drug_no_fallback_on_openfda_drift(tools):
    respx.get(url__regex=rf"{BASE}/drug/label\.json\?.*").mock(return_value=httpx.Response(200, json={"meta": {}}))
    res = await tools["drug"]("advil")
    assert res["source"] == "openfda" and res["suspect_drift"] is True
```
- [ ] **Step 2: 跑测试确认失败**
运行 `pytest tests/test_openfda.py tests/test_dailymed.py -q`。预期：FAILED，`KeyError: 'drug'`。
- [ ] **Step 3: 实现 `drug` 并移除 `openfda` / `dailymed`**
在 `tools/clinical.py` 实现 `drug`（`guarded_tool(..., name="drug", source="drug")`）：
  - aspect → endpoint：`label`→`drug/label`、`adverse_event`→`drug/event`、`enforcement`→`drug/enforcement`。
  - `label` 且 `query` 不含 `:` → 拼 `openfda.brand_name:"<q>"+OR+openfda.generic_name:"<q>"+OR+openfda.substance_name:"<q>"`；含 `:` 原样透传。
  - fallback 四条件（aspect=label、source=auto、skip==0、openFDA 返回 total==0）→ 再查 DailyMed，返回体加 `fallback_from: "openfda"`；DailyMed 也空时保留 `fallback_from` 与 `count: 0`。
  - `ProviderError` 不回退，直接 `provider_error_payload(exc, "openfda")`；DailyMed 错误用 `provider_error_payload(exc, "dailymed")`。
  - `source="dailymed"` 且（aspect≠label 或 query 含 `:` 或 skip>0）→ `tool_error` + hint。
  同时在 `tools/chem_sources.py` 删除 `dailymed` 工具与 provider 绑定。
- [ ] **Step 4: 跑测试确认通过**
运行 `pytest tests/test_openfda.py tests/test_dailymed.py -q`。预期：全部 PASSED。
- [ ] **Step 5: 提交**
```bash
git add src/scientific_data_mcp/tools/clinical.py src/scientific_data_mcp/tools/chem_sources.py \
        tests/test_openfda.py tests/test_dailymed.py
git commit -m "feat(tools): merge openfda and dailymed into drug tool with auto fallback"
```

---

### Task 5: `EXPECTED_TOOLS` 27、live_smoke 与全部文档/记忆同步

**Files:**
- Modify: `tests/test_server.py:5-101`, `scripts/live_smoke.py:24-124`
- Modify: `README.md`, `AGENTS.md`, `pyproject.toml:8`, `docs/CREDENTIALS.md`, `docs/research/kdense-coverage.md`, `docs/计划.md`
- Modify: `docs/memory/{MEMORY,tool-surface-v0.4,chebi-bindingdb,kegg-dailymed,rhea-mcsa,unichem-sabio,brenda,string-openfda-clinicaltrials,boundary-with-siblings}.md`

**Interfaces:**
- Consumes: `server.build_server`, `tools.register_all`
- Produces: 27 基础工具（+ `material`、`enzyme_brenda` 共 29）；`scripts/live_smoke.py` `CASES: list[tuple[str, dict, dict]]` 与 `expect` 判定逻辑

- [ ] **Step 1: 写失败测试（27 工具集合 + 新 schema 断言 + README 一致性校验）**
更新 `tests/test_server.py`：`EXPECTED_TOOLS` 改为 27 个新名、`BRENDA_TOOLS = {"enzyme_brenda"}`、`test_guarded_tools_keep_their_input_schema` 校验 `compound`/`enzyme`/`drug` schema，并新增：
```python
import re
from pathlib import Path

async def test_readme_tool_table_matches_registered_tools():
    readme = Path("README.md").read_text(encoding="utf-8")
    # 只匹配「工具表」的行：| `tool_name` | 源 | ...；覆盖表/改名对照表都不长这样
    names = set(re.findall(r"^\| `([a-z_]+)` \|", readme, re.M))
    assert names == EXPECTED_TOOLS | MATERIALS_TOOLS | BRENDA_TOOLS
```
- [ ] **Step 2: 跑测试确认失败**
运行 `pytest tests/test_server.py -q`。预期：FAILED，README 工具表或 `EXPECTED_TOOLS` 与旧文档不一致。
- [ ] **Step 3: 同步 `scripts/live_smoke.py` 与全部文档/记忆**
  - `scripts/live_smoke.py`：受影响 9 条合并为 5 条（`compound`、`enzyme`×3 aspect、`drug(query="advil", aspect="label")`），同步改名；第三列改为 `expect: dict`，循环内判定 `error` 或不满足 `expect` 即 `FAIL`（`drug(label)`、`compound`、`enzyme(reactions)` 设 `{"min_total": 1}`，`mechanism`/`kinetics` 仅断言无 error）。
  - 更新 `README.md`（10 分组表按新名重排 + 覆盖表计数改为 化合物 3 / 生物活性与药物 3 / 通路与酶 3、合计 29/27 + 「0.21.0 改名对照」6 行（**必须写成 bullet 列表，不要写成以反引号名开头的表格**，否则会被 Step 1 的 README 一致性测试误当成工具行） + Docker 章节里 "连上后 `tools/list` 拿到 33 个工具（不配 key 时 31 个）" 改成 29/27）、`AGENTS.md`（工具数与名字）、`pyproject.toml:8`（"27 tools — 29 with free keys"）、`docs/CREDENTIALS.md`（`brenda`→`enzyme_brenda`）、`docs/research/kdense-coverage.md`、9 个 `docs/memory/*.md`、`docs/计划.md`（仅文末加一行指向 README）。
  - 仓库外但要同步：`gh repo edit xyonium/scientific-data-mcp --description "…27 tools — 29 with free keys…"`（GitHub About 现在写的是 31/33，发版后会过期）。
- [ ] **Step 4: 全量测试与 lint 验证**
运行 `pytest -q && ruff check .`。预期：全部 PASSED，ruff 0 errors。
- [ ] **Step 5: 提交（含工作区既有 0.21.0 改动）**
```bash
git add tests/test_server.py scripts/live_smoke.py README.md AGENTS.md pyproject.toml \
        docs/CREDENTIALS.md docs/research/kdense-coverage.md docs/计划.md docs/memory/ \
        docs/superpowers/specs/2026-12-14-tool-surface-consolidation-design.md \
        docs/superpowers/plans/2026-12-14-tool-surface-consolidation.md
git commit -m "docs(tools): align server tests, live smoke and docs to 27/29 tool surface"
```

---

### Task 6: 发布准备（0.21.0 tag、部署与回滚，无代码改动）

**Files:** 无代码改动 | **Interfaces:** 无

- [ ] **Step 1: 人工跑 live smoke 验证真实上游（特别是 openFDA `+OR+`）**
运行 `.venv/bin/python scripts/live_smoke.py`。预期：全绿退出码 0，`drug`（`advil`）、`compound`、`enzyme(reactions)` 均满足 `min_total >= 1`。
- [ ] **Step 2: 打 `v0.21.0` tag 触发 PyPI 发布（hatch-vcs）**
```bash
git tag -a v0.21.0 -m "v0.21.0: consolidate tool surface 33 -> 29 (breaking renames)"
git push origin main v0.21.0
```
确认 `publish.yml`（仓库变量 `PYPI_PUBLISH=true`）将 `scientific-data-mcp==0.21.0` 推上 PyPI，Release Notes 附 6 条改名对照表。
- [ ] **Step 3: 部署机升级与 Open WebUI 复选**
部署机执行 `docker restart mcp-scientific-data-mcp-1`（entrypoint 按 PyPI 最新版重装，无需重建镜像），然后验证线上工具面：
```bash
curl -sS -X POST https://mcp.savorcare.com/science/mcp \
  -H 'Content-Type: application/json' -H 'Accept: application/json, text/event-stream' \
  -d '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"probe","version":"1"}}}'
```
预期 `serverInfo.version` 为 0.21.0；`tools/list` 返回 29 个工具。之后在 Open WebUI 聊天界面重新勾选 `compound`/`compound_similar`/`compound_map`/`enzyme`/`enzyme_brenda`/`drug`。
- [ ] **Step 4: 回滚预案确认**
若 0.21.0 出现线上回归：容器固定环境变量 `SCIENTIFIC_DATA_MCP_VERSION=0.20.1` 并重启（或从旧提交重打 `v0.20.x` tag 发布）。
