# 工具面收敛（33 → 29）设计

> 日期：2026-12-14 ｜ 状态：待批准 ｜ 影响版本：0.21.0（破坏性改名）

## 意图

工具数从 31（配 key 33）收敛到 27（配 key 29）。动机不是省 token（31 个工具的定义约 9.6k tokens，合并 3 组约省 1.3k），而是**降低选错工具的概率**：现状有 `chem_compound` / `compound_lookup` 这种同问句不同库的并列，模型每次都要先判断"该查哪个库"。

只做"同问句、同主键、同鉴权"三条都成立的合并；不做 op 大工具、不做 fan-out 组合工具（理由见「已否方案」）。

## 目标

- 三个合并：`compound`（PubChem+ChEBI+KEGG）、`enzyme`（Rhea+M-CSA+SABIO-RK）、`drug`（openFDA+DailyMed）。
- 新家族统一前缀：`compound_*`、`enzyme_*`；受影响工具的改名见映射表。
- 修掉 openFDA provider 的 `+` 编码问题（现在带 `+OR+` 的查询会**静默返回 0 条**）。
- README 工具表、AGENTS.md、`docs/memory/`、live smoke、测试全部对齐新名字。

**非目标**：不动 provider 层的取数与归一化；不改未列出的 20 个工具的行为；不引入 `op="record"|"search"` 这类形态切换；不做 `gene_profile` 式 fan-out；不合并 `material`/`cod_crystals`（见已否方案）。

## 约束

- 反幻觉纪律不变：只返回上游真实字段，缺字段省略；失败返回 `{"error", "source"}`，工具永不抛异常；`guarded_tool` 兜底。
- 列表统一 `{source, source_url, count, total?, next_*?, items}`。**provider 错误**与返回体里的 `source` 必须是真实上游（`pubchem|chebi|kegg|rhea|mcsa|sabio|openfda|dailymed`）；`guarded_tool` 注册时的静态 `source` 用家族标签（`compound` / `enzyme` / `drug`），它只会在适配器 bug 这种兜底路径上出现——与现有 `protein_record` 注册为 `protein`、`compound_lookup` 注册为 `compound` 一致。
- docstring 是 LLM 唯一说明书：每个参数的生效条件必须写清（本仓库已有先例：`sabio` 的 `page`、`protein_interactions` 的 `min_score`）。
- 版本只来自 git tag（hatch-vcs）。

## 方案

选定：**按域合并 + 受影响家族统一前缀**（用户拍板 B）。

已否方案：

| 方案 | 否掉的理由 |
|---|---|
| 合并 `material` + `cod_crystals` | 一个 key-gated + DFT 计算值，一个免 key + 实验晶胞；合并后无 key 时工具"半残"，且模型易把带隙当实验值 |
| 合并 `opentargets` / `monarch_associations` / `gwas_associations` | 主键体系异构（Ensembl/EFO vs HPO/MONDO curie vs rsID）。合并后模型能拼出 `source="opentargets"` + `rsid=...` + `p_value_max=...`，过滤条件被静默忽略 → **看起来正常但错的结果** |
| 合并 `protein_record` / `protein_search` | 单条 vs 列表；只省 1 个名字却引入 `op` 参数与 `identifier|query` 二选一 |
| `gene_profile` / `drug_profile` fan-out | 单次延迟 ×2–4、返回体膨胀、部分失败要分段报错；不值得为省 2 个工具付这个代价 |
| 全量前缀（`clinvar`→`gene_variants`、`opentargets`→`disease_targets`…） | 这些是**已有明确语义的独立源工具**，改名要动 30+ 处文档/记忆引用，换不来选择收益。只给新建/受影响的家族加前缀 |

## 最终工具面（29 个：27 基础 + 2 需 key）

| # | 工具 | 组 | 源 | 相对现状 |
|---|------|----|----|----------|
| 1 | `compound` | 化合物 | PubChem / ChEBI / KEGG | 合并 `chem_compound` + `compound_lookup` |
| 2 | `compound_similar` | 化合物 | PubChem | 改名（原 `chem_similar_compounds`） |
| 3 | `compound_map` | 化合物 | UniChem | 改名（原 `unichem_map`） |
| 4 | `chembl_data` | 活性 | ChEMBL | 不变 |
| 5 | `bindingdb_ligands` | 活性 | BindingDB | 不变 |
| 6 | `protein_record` | 蛋白 | UniProt / RCSB / AlphaFold | 不变 |
| 7 | `protein_search` | 蛋白 | UniProt / RCSB | 不变 |
| 8 | `protein_map_ids` | 蛋白 | UniProt | 不变 |
| 9 | `protein_annotations` | 蛋白 | InterPro / QuickGO | 不变 |
| 10 | `protein_interactions` | 蛋白 | STRING / BioGRID* | 不变 |
| 11 | `gene_record` | 基因 | NCBI Gene / Ensembl | 不变 |
| 12 | `gene_expression` | 基因 | GTEx | 不变 |
| 13 | `clinvar` | 基因 | ClinVar | 不变 |
| 14 | `geo_datasets` | 组学 | GEO | 不变 |
| 15 | `cancer_studies` | 组学 | GDC / cBioPortal | 不变 |
| 16 | `opentargets` | 疾病 | Open Targets | 不变 |
| 17 | `phenotypes` | 疾病 | HPO | 不变 |
| 18 | `gwas_associations` | 疾病 | GWAS Catalog | 不变 |
| 19 | `monarch_associations` | 疾病 | Monarch | 不变 |
| 20 | `clinpgx` | 疾病 | ClinPGx | 不变 |
| 21 | `pathways` | 酶/通路 | Reactome | 不变 |
| 22 | `enzyme` | 酶/通路 | Rhea / M-CSA / SABIO-RK | 合并三者 |
| 23 | `enzyme_brenda` | 酶/通路 | BRENDA（需注册） | 改名（原 `brenda`） |
| 24 | `pubmed_record` | 文献 | PubMed | 不变 |
| 25 | `clinical_trials` | 临床 | ClinicalTrials.gov | 不变 |
| 26 | `who_data` | 公卫 | WHO GHO | 不变 |
| 27 | `drug` | 药物 | openFDA / DailyMed | 合并两者 |
| 28 | `material` | 材料 | Materials Project（需 key） | 不变 |
| 29 | `cod_crystals` | 材料 | COD | 不变 |

## 合并 1：`compound`

```python
compound(identifier: str, source: str = "pubchem", id_type: str = "name",
         properties: list[str] | None = None, limit: int = 5) -> dict
```

| 参数 | 生效条件 | 校验 |
|---|---|---|
| `identifier` | 全部 | 非空 |
| `source` | 全部 | `pubchem` / `chebi` / `kegg`，否则 `tool_error` + hint |
| `id_type` | 仅 `pubchem` | `name` / `cid` / `smiles` / `inchikey`；`source != pubchem` 且 `id_type != "name"` → `tool_error` + hint「id_type 只对 pubchem 生效」 |
| `properties` | 仅 `pubchem` | 未知属性名 → 现有 `PROPERTY_MAP` hint；非 pubchem 传了 → `tool_error` + hint |
| `limit` | 仅 `chebi` / `kegg` | 1–10，默认 5；pubchem 忽略（固定 1 条，docstring 写明） |

返回统一为列表 envelope（`chem_compound` 的 `record` 键**消失**）：

```json
{"source": "pubchem", "source_url": "...", "count": 1, "items": [{"cid": 2244, "...": "..."}]}
```

`chebi` / `kegg` 的 `items` 形状与今天的 `compound_lookup` 完全一致。

**未命中语义统一为 `count: 0`**：三个 source 都是 `{"source": <真实源>, "count": 0, "total": 0, "items": []}`，不返回 error（仓库规则：空结果是正常答案）。今天 `chem_compound` 未命中返回 `not_found` 错误，这次一并改掉，`test_tools_chemistry.py` 的相应断言改成 `count == 0`。

## 合并 2：`enzyme`

```python
enzyme(query: str, aspect: str = "reactions", limit: int = 10, page: int = 1) -> dict
```

| aspect | 上游 | `query` 接受 | limit 上限 | 额外参数 |
|---|---|---|---|---|
| `reactions`（默认） | Rhea | EC / ChEBI id / 化合物名 / Rhea id | 50 | — |
| `mechanism` | M-CSA | EC / UniProt accession / 数字 M-CSA id | 20 | — |
| `kinetics` | SABIO-RK | 仅完整 EC | 50 | `page` 1–10000 |

`query` 的判别顺序（`aspect="mechanism"` 时）：EC 正则 → `^[0-9]+$` 判为 M-CSA id → **规范 UniProt accession 正则** `^(?:[OPQ][0-9][A-Z0-9]{3}[0-9]|[A-NR-Z][0-9](?:[A-Z][A-Z0-9]{2}[0-9]){1,2})$`（自动 upper）→ 都不匹配则 `tool_error` + hint「M-CSA 只支持 EC / UniProt accession / 数字 id，没有名称检索」。

不用原来的宽松 `^[A-Z0-9]{6,10}$`：`ASPIRIN`、`INSULIN` 这类 6–10 位大写词会被当成 accession 发出去，M-CSA 返回空，模型得到的是「没有机制数据」而不是「你传错了」——正是本设计要消灭的那种假阴性。

`limit` 默认 10；超过当前 aspect 的上限 → `tool_error`，hint 里带该 aspect 的上限值。`page` 只在 `kinetics` 生效，其余 aspect 传入非 1 值 → 忽略并在 docstring 写明（不报错，因为它有默认值）。

返回：

```json
{"source": "rhea", "source_url": "...", "aspect": "reactions", "count": 3, "total": 12, "items": [...]}
```

`kinetics` 额外带 `next_page`（与今天的 `sabio_kinetics` 一致）。三个源的返回体本来就同构，这是最"零代价"的合并。

## 合并 3：`drug`

```python
drug(query: str, aspect: str = "label", source: str = "auto",
     limit: int = 3, skip: int = 0) -> dict
```

| aspect | 上游 | `query` 语义 |
|---|---|---|
| `label`（默认） | openFDA `drug/label`，空结果时 DailyMed | 含 `:` → 原样透传 openFDA 表达式；否则当作**药名** |
| `adverse_event` | openFDA `drug/event` | 原样 openFDA 表达式（field:term） |
| `enforcement` | openFDA `drug/enforcement` | 原样 openFDA 表达式 |

`source` 矩阵：

| source | label | adverse_event / enforcement |
|---|---|---|
| `auto`（默认） | openFDA → 空则 DailyMed | openFDA |
| `openfda` | 只查 openFDA | openFDA |
| `dailymed` | 只查 DailyMed | `tool_error` + hint「DailyMed 只有说明书元数据」 |

药名（`label` 且不含 `:`）时构造的 openFDA 查询：

```
openfda.brand_name:"<q>"+OR+openfda.generic_name:"<q>"+OR+openfda.substance_name:"<q>"
```

fallback **只在四个条件同时成立时**触发：

1. `aspect == "label"` 且 `source == "auto"`；
2. `query` 不含 `:`（含 `:` 视为 openFDA 表达式，原样透传，不回退）；
3. `skip == 0`（分页请求不回退——否则「第 N 页」会被静默换成 DailyMed 第 1 页）；
4. openFDA 调用**成功**且 `total == 0`。429 / auth / 5xx / `UpstreamDrift` 一律照常返回错误，不回退（`suspect_drift` 必须让用户看见，不能被 DailyMed 命中掩盖）。

fallback 命中时返回体加两个字段：`"source": "dailymed"`、`"fallback_from": "openfda"`。DailyMed 也空时仍返回 `fallback_from`、`count: 0`（说明两个源都查过，而不是只查了一个）。

`source="dailymed"` + 含 `:` 的 query → `tool_error` + hint「DailyMed 只接受药名」。

`limit` 1–10 默认 3（openFDA 一条 label ~10 KB，默认小）。`skip` 0–1000 只有 openFDA 支持：`source="dailymed"` 且 `skip > 0` → `tool_error` + hint「DailyMed 不支持分页」；`auto` 模式下 `skip > 0` 按上面的规则不回退，所以不会出现「把 skip 丢给 DailyMed」的情况。

### 必须同时修的 provider bug

`OpenFdaProvider.search` 现在把 `search` 放进 `params`，httpx 会把 `+` 编码成 `%2B`；openFDA 只认字面 `+OR+`，于是**带 OR 的表达式静默返回 0 条**（实测：`openfda.brand_name:"advil"+OR+openfda.generic_name:"advil"` 经 httpx 发送 total=0，用字面 `+` 发送 total=39；404/0 条在 provider 里被当作正常空结果，所以不报错）。

修法：provider 自己拼完整 query string，不再用 `params`：

```python
q = quote(query, safe="+:")          # 其余字符（含引号）交给编码
url = f"{base}/{endpoint}.json?search={q}&limit={limit}&skip={skip}"
if self._key: url += f"&api_key={self._key}"
resp = await self.http.get_response(url, allow_status=(404,))
```

注意 `httpx.URL(url, params={...})` 会**丢掉**原 query（实测只剩 `?limit=1`），所以 limit/skip 必须一起拼进字符串、且 `params=None`。

## 改名映射（给迁移与文档用）

| 旧名 | 新名 |
|---|---|
| `chem_compound` + `compound_lookup` | `compound` |
| `chem_similar_compounds` | `compound_similar` |
| `unichem_map` | `compound_map` |
| `rhea_reactions` + `mcsa_sites` + `sabio_kinetics` | `enzyme` |
| `brenda` | `enzyme_brenda` |
| `openfda` + `dailymed` | `drug` |
| 其余 20 个 | 不变 |

## 影响面

- 代码：`tools/chemistry.py`（compound + compound_similar）、`tools/chem_sources.py`（compound_map、移除 dailymed）、`tools/enzymes.py`（enzyme + enzyme_brenda）、`tools/clinical.py`（drug，移除 openfda）、`providers/openfda.py`（query 构造）、`tools/__init__.py` 不变（仍按模块注册）。
- 测试：`tests/test_server.py`（`EXPECTED_TOOLS` 27 个；新增合并工具的 schema 断言）、`test_tools_chemistry.py`、`test_compound_lookup.py`/`test_chebi.py`/`test_kegg.py`（改调 `compound`）、`test_rhea.py`/`test_mcsa.py`/`test_sabio.py`（aspect 分支）、`test_openfda.py`/`test_dailymed.py`（fallback 与透传）、`test_unichem.py`（改名）、`test_brenda.py`（改名）、`test_cli.py` 若断言工具数则同步。
- 脚本：`scripts/live_smoke.py` 的 `CASES`（8 条并成 3 条，每条覆盖一个 aspect 分支）。
- 文档：README 10 个分组表（按新名重排，`compound`/`enzyme`/`drug` 各一行并注明 source/aspect）+ 覆盖表计数改为 化合物 3 / 生物活性与药物 3 / 通路与酶 3，合计 29（27 基础）+ 工具表前加一张「0.21.0 改名对照」小表（6 条映射，作为这次破坏性变更的说明书）；AGENTS.md（工具数与名字）；`docs/CREDENTIALS.md`（`brenda` → `enzyme_brenda`）；`docs/research/kdense-coverage.md`（「工具 `brenda`」）；`pyproject.toml` 描述里的 "31 tools — 33 with free keys" → "27 tools — 29 with free keys"；`docs/memory/` 里 9 个引用旧名的笔记（MEMORY.md、tool-surface-v0.4.md、chebi-bindingdb.md、kegg-dailymed.md、rhea-mcsa.md、unichem-sabio.md、brenda.md、string-openfda-clinicaltrials.md、boundary-with-siblings.md）；`docs/计划.md` 只在文末加一行指向 README。

## 测试与验证

1. `pytest -q` 全绿；`ruff check .` 干净。
2. 新增：`test_server.py` 断言 `{tool.name} == EXPECTED_TOOLS`（27）；断言 `compound` 的 `items`/`count` 形状；断言 `enzyme` 三个 aspect 的 source 与 limit 上限；断言 `drug` 的 auto fallback 返回 `fallback_from`。
3. 新增（防回归）：openFDA 单测用 respx 断言**出站 URL 里是字面 `+OR+`**（不是 `%2B`），并保留一条 live smoke：`drug(query="advil", aspect="label")` 应 total > 0。
4. 新增（可选，builder 决定）：一个测试解析 README 工具表的名字集合，与 `EXPECTED_TOOLS ∪ {material, enzyme_brenda}` 比对，防文档漂移。
5. live smoke：`scripts/live_smoke.py` 的 `CASES` 从 9 条并成 **5 条**（`compound`、`enzyme`×3 aspect、`drug`）。现在第三列没被使用（`for name, kwargs, _ in CASES`），改成 `expect` 字典并真的判定：`FAIL` 条件 = 出现 `error` **或** 不满足 `expect`。至少 `drug(label, auto)` 与 `compound` 加 `min_total: 1`，`enzyme(reactions)` 加 `min_total: 1`；`mechanism` / `kinetics` 只断言无 error（上游数据稀疏，断言非空会误报）。没有这一步，openFDA 的 OR 回归会以 `count: 0` 静默 PASS。

## 发布与部署

1. 合入后打 `v0.21.0` tag → CI `publish.yml`（需仓库变量 `PYPI_PUBLISH=true`）→ PyPI。
2. 部署机：`docker restart mcp-scientific-data-mcp-1`（entrypoint 启动时按 PyPI 最新版重装，无需重建镜像）。
3. Open WebUI：工具服务器授权是按 server 的，不用改配置；但**聊天里已勾选的工具会消失**，需要重新选一次（`drug`/`enzyme`/`compound` 是新名字）。
4. 回滚：tag `v0.20.x` 重发 + 把容器固定到该版本（`SCIENTIFIC_DATA_MCP_VERSION=0.20.1`）。

## 风险

| 风险 | 缓解 |
|---|---|
| openFDA URL 改动的回归会让 OR 查询再次静默返回 0 | respx 断言出站字面 `+OR+` + live smoke 断言 total > 0 |
| `enzyme` 的 query 判别把 UniProt 误判成 M-CSA id（纯数字 id vs 字母数字 accession 不重叠，风险低） | 判别顺序固定并各自有测试；失败给明确 hint 而不是空结果 |
| 文档/记忆漂移（旧名字散落 7–18 个文件） | 影响面清单逐条勾；可选加 README↔代码一致性测试 |
| 破坏性改名打断用户既有习惯 | 版本号 0.21.0 + README 顶部工具映射表 + 发布说明列改名清单 |

## 基线

当前工作区已有的未提交改动（README 覆盖范围/工具表、`docs/CREDENTIALS.md`、`pyproject.toml` 描述、本设计文档）属于 0.21.0 的一部分，implementer **直接在当前工作区上继续改**，不要 reset 到 HEAD；提交时一并纳入。

## 留给 builder 的决定

- 合并工具的内部实现方式（一个 dispatcher 函数 vs 每个 aspect 一个私有 helper 再包一层）——只要保持 `guarded_tool` 的 catch-all 与 `provider_error_payload(exc, 真实source)`。
- `compound` 的 `items` 是否对 pubchem 保留 `record` 字段的双写（本设计**不双写**，只 `items`）。
- README 一致性测试是否要加（第 4 条）。
- `docs/计划.md` 属历史状态文档，不回填新名字，只在文末加一行"工具面已在 0.21.0 收敛，见 README"。
