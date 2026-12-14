# scientific-data-mcp

[![PyPI](https://img.shields.io/pypi/v/scientific-data-mcp.svg)](https://pypi.org/project/scientific-data-mcp/)

科研**实体数据** MCP：把 **37 个官方源的免费 API** 收进**一套统一工具面** —— **27 个基础工具**（配 Materials Project / BRENDA 免费 key 后 **29 个**），**34 个源完全免 key**，另外 3 个只需免费 key/账号。同类输入输出的源合并成一个工具，用 `kind` / `by` / `source` / `aspect` 参数切换；全部直连上游官方 API，不经过转售额度或中转计费。

> 与 [paper-search](https://github.com/xyonium/paper-search)（文献检索 + RAG）、[finance-mcp](https://github.com/xyonium/finance-mcp)（金融/宏观）互补，不做重复。

## 覆盖范围

10 个大类。`*` 表示该源需免费 key/账号；其中只有 Materials Project 与 BRENDA 会新增工具（+2），BioGRID 只解锁 `protein_interactions` 的一个 source。

| 大类 | 上游源 | 工具数 |
|------|--------|--------|
| 化合物与化学信息 | PubChem、ChEBI、KEGG、UniChem | 3 |
| 生物活性与药物 | ChEMBL、BindingDB、DailyMed、openFDA | 3 |
| 蛋白·结构·注释 | UniProt、RCSB PDB、AlphaFold DB、InterPro、QuickGO | 4 |
| 蛋白互作 | STRING、BioGRID* | 1 |
| 基因与变异 | NCBI Gene、Ensembl、ClinVar | 2 |
| 疾病·表型·关联 | Open Targets、HPO、GWAS Catalog、Monarch、ClinPGx | 5 |
| 通路与酶 | Reactome、Rhea、M-CSA、SABIO-RK、BRENDA* | 3 |
| 临床·文献·公共卫生 | PubMed、ClinicalTrials.gov、WHO GHO | 3 |
| 组学与癌症 | GEO、GTEx、GDC、cBioPortal | 3 |
| 材料与晶体 | Materials Project*、COD | 2 |
| **合计** | **37 源**（34 免 key + 3 需 key） | **29**（27 基础 + 2 需 key 启用） |

查询主线是**化合物 → 活性/药物 → 蛋白结构与互作 → 基因/变异 → 疾病/表型 → 通路/酶 → 临床/文献**；组学（GEO / GTEx / GDC / cBioPortal）与材料/晶体（MP / COD）作为并列领域放在同一套工具面里，每条结果都带 `source_url` 回上游记录页。

## 定位

| 项目 | 管什么 | 不管 |
|------|--------|------|
| [finance-mcp](https://github.com/xyonium/finance-mcp) | 金融/宏观行情 | 科研 |
| [paper-search](https://github.com/xyonium/paper-search) | 学术**文献**检索 + RAG 入 OpenWebUI | 实体数据 |
| **scientific-data-mcp**（本项目） | 科研**实体数据**：化合物、活性、蛋白、结构、文献元数据 | 跨库文献检索、全文下载、RAG |

**边界一句话**：paper-search 管"找论文/读论文/入 RAG"，本项目管"查实体数据"。PubMed 只做 pmid/doi → 结构化记录，不做 `pubmed_search`。

## 为什么

kimi datasource 把一批本来就免 key 的官方科研 API（PubChem / ChEMBL / UniProt / PDB / PubMed）包装成收费额度源。finance-mcp 在 2026-09-13 的去重中把这批源摘除，每源都有 live 实测的免费端点证据（见 [`docs/research/kimi-sources/`](./docs/research/kimi-sources/)）。本项目是这批源的免费直连落点。

## 源与工具

34 个免 key 源 = 上表去掉 3 个标 `*` 的源。可选 key 只影响速度或配额：`NCBI_API_KEY` 让 PubMed / NCBI Gene / ClinVar / GEO 从 3 → 10 req/s，openFDA key 只提配额上限。**Materials Project、BioGRID、BRENDA 需要免费 key/账号**，门控方式不同：MP 未配时 `material` 不注册（工具列表里不出现）；BRENDA 未配时 `enzyme_brenda` 不注册；BioGRID 未配时 `protein_interactions(source="biogrid")` 返回明确错误，STRING 仍可用。申请步骤见 [docs/CREDENTIALS.md](./docs/CREDENTIALS.md)。

**0.21.0 改名对照**（破坏性收敛 33 → 29，未列出的 20 个工具不变）：

- `chem_compound` + `compound_lookup` → `compound`（`source="pubchem"|"chebi"|"kegg"`）
- `chem_similar_compounds` → `compound_similar`
- `unichem_map` → `compound_map`
- `rhea_reactions` + `mcsa_sites` + `sabio_kinetics` → `enzyme`（`aspect="reactions"|"mechanism"|"kinetics"`）
- `brenda` → `enzyme_brenda`
- `openfda` + `dailymed` → `drug`（`aspect="label"|"adverse_event"|"enforcement"`，`source="auto"|"openfda"|"dailymed"`）

下表按「化合物 → 活性 → 蛋白 → 互作 → 基因 → 疾病 → 通路/酶 → 临床文献 → 组学 → 材料」分类，与上面的覆盖范围一一对应；`*` 表示该源需免费 key/账号（未配置时对应工具或 source 不注册）。

**化合物与化学信息** —— PubChem / ChEBI / KEGG / UniChem

| 工具 | 源 | 说明 |
|------|----|------|
| `compound` | PubChem / ChEBI / KEGG | `source="pubchem"`（默认）：`identifier` + `id_type`（name/cid/smiles/inchikey）+ 可选 `properties`；`source="chebi"`：名称或 `CHEBI:...`；`source="kegg"`：名称或 `C...`（学术免费、商用需许可）；统一列表 envelope，未命中返回 `count: 0` |
| `compound_map` | UniChem | InChIKey → 跨库化合物 ID（ChEMBL/ChEBI/PubChem/DrugBank…）+ 记录 URL |
| `compound_similar` | PubChem | 结构相似性（POST + ListKey 轮询），只返回 CID 列表 |

**生物活性与药物** —— ChEMBL / BindingDB / DailyMed / openFDA

| 工具 | 源 | 说明 |
|------|----|------|
| `bindingdb_ligands` | BindingDB | UniProt 靶点 + nM cutoff → ligand SMILES / 亲和力；~1 req/s |
| `chembl_data` | ChEMBL | `kind="search"`（query/resource）、`"activities"`（chembl_id 或 target_chembl_id）、`"mechanisms"`（chembl_id）；统一列表 envelope |
| `drug` | openFDA / DailyMed | `aspect="label"`（openFDA `drug/label`；纯药名 `source="auto"` 且 `skip=0` 无结果自动回退 DailyMed SPL 标签元数据）、`"adverse_event"`（`drug/event`）、`"enforcement"`（`drug/enforcement`）；可选 `OPENFDA_API_KEY` 只提额度 |

**蛋白·结构·注释** —— UniProt / RCSB PDB / AlphaFold DB / InterPro / QuickGO

| 工具 | 源 | 说明 |
|------|----|------|
| `protein_record` | UniProt / RCSB PDB / AlphaFold DB | `kind="uniprot"` 取条目（可选全序列）；`kind="pdb"` 取结构条目 + 实体摘要；`kind="alphafold"` 取预测模型 |
| `protein_search` | UniProt / RCSB PDB | `kind="uniprot"` 用 UniProt 查询语法；`kind="pdb"` 全文检索；统一 `next_cursor` |
| `protein_map_ids` | UniProt | 官方 ID Mapping（submit → poll） |
| `protein_annotations` | InterPro / QuickGO | `source="interpro"` 取结构域/家族条目；`source="quickgo"` 取 GO 注释 |

**蛋白互作** —— STRING / BioGRID*

| 工具 | 源 | 说明 |
|------|----|------|
| `protein_interactions` | STRING / BioGRID* | `source="string"`：combined + 分通道 evidence score，`min_score` 0-1000；`source="biogrid"`：实验系统、system type、PubMed；`genes` 支持 `BRCA1\|BRCA2` |

**基因与变异** —— NCBI Gene / Ensembl / ClinVar

| 工具 | 源 | 说明 |
|------|----|------|
| `gene_record` | NCBI Gene / Ensembl | `kind="ncbi"`：符号或 Gene ID；`kind="ensembl"`：符号或 Ensembl ID + organism taxid；单记录 |
| `clinvar` | ClinVar | 按基因/变异/临床意义检索；返回 VCV、分类、review status、条件、基因、蛋白改变 |

**疾病·表型·关联** —— Open Targets / HPO / GWAS Catalog / Monarch / ClinPGx

| 工具 | 源 | 说明 |
|------|----|------|
| `opentargets` | Open Targets | `entity="target"` 查靶点→疾病关联；`entity="disease"` 查疾病→靶点关联；score 0-1 |
| `phenotypes` | HPO | 表型短语或 `HP:...` → Human Phenotype Ontology 术语 |
| `gwas_associations` | GWAS Catalog | rs id / EFO 性状 id / 性状名 / 基因 → SNP-性状关联、p 值、效应等位、PMID |
| `monarch_associations` | Monarch | HGNC/MONDO/HP curie → 基因-疾病、基因-表型、疾病-表型关联 |
| `clinpgx` | ClinPGx (PharmGKB) | 基因 ± 药物 → 药物基因组摘要注释、证据等级、等位/表型、指南；≤2 req/s |

**通路与酶** —— Reactome / Rhea / M-CSA / SABIO-RK / BRENDA*

| 工具 | 源 | 说明 |
|------|----|------|
| `enzyme` | Rhea / M-CSA / SABIO-RK | `aspect="reactions"`（Rhea：EC/ChEBI/化合物/Rhea id → 生化反应方程）、`"mechanism"`（M-CSA：EC/UniProt/数字 id → 催化机制与残基）、`"kinetics"`（SABIO-RK：完整 EC → 动力学参数 + 实验条件 + 文献） |
| `enzyme_brenda` | BRENDA* | 酶 EC → `kind="km"/"kcat"/"ki"/"kcat_km"/"substrates"/"names"/"engineering"`；SOAP，1 req/s；未配置时工具不注册 |
| `pathways` | Reactome | 按基因/通路名检索通路；默认人类，传空字符串查所有物种 |

**临床·文献·公共卫生** —— PubMed / ClinicalTrials.gov / WHO GHO

| 工具 | 源 | 说明 |
|------|----|------|
| `pubmed_record` | PubMed | pmid / doi → 标题、作者、期刊、年卷期页、摘要、DOI、PMCID（只做记录，不做跨库检索） |
| `clinical_trials` | ClinicalTrials.gov v2 | 自由文本检索 + `status` 过滤；NCT id/标题/状态/分期/干预/入组/赞助方 + `next_cursor` |
| `who_data` | WHO GHO | 指标代码 → 国家/年份/性别的健康统计（如 `WHOSIS_000001`） |

**组学与癌症** —— GEO / GTEx / GDC / cBioPortal

| 工具 | 源 | 说明 |
|------|----|------|
| `geo_datasets` | GEO (NCBI) | 按基因/疾病/平台检索 GDS；返回 GSE、标题、摘要、物种、样本数、发布日期、PMID |
| `gene_expression` | GTEx | Ensembl gene id → 各组织 median 表达（TPM） |
| `cancer_studies` | GDC / cBioPortal | `source="gdc"` 查 NCI GDC 项目；`source="cbioportal"` 查 cBioPortal 研究；统一列表 |

**材料与晶体** —— Materials Project* / COD

| 工具 | 源 | 说明 |
|------|----|------|
| `material` | Materials Project* | `by="id"` 单条；`by="formula"/"chemsys"/"elements"` 检索；返回 band gap、hull 能量、密度、稳定性、晶系概要 |
| `cod_crystals` | COD | 按 COD id/化学式/元素/文本查实验晶体；晶胞、空间群、文献；主站抽风时自动切镜像 |

所有工具只返回上游真实字段：缺字段就是上游没有，不推断、不补全。失败返回 `{"error": ..., "source": ...}`，不会让一次调用炸掉整轮对话。

如果错误里出现 `"suspect_drift": true` / `"action": "contact_admin"`，表示**上游返回结构与适配器不一致（接口可能漂移）**，不是限流或网络问题：不要用相同参数重试，请告知用户联系管理员更新对应 provider。`rate_limited` / `unavailable` / `auth` / `not_found` 不带这个标记。

## 安装

```bash
pip install scientific-data-mcp
# 或
uvx scientific-data-mcp
# 开发安装
uv venv --python 3.12 .venv
uv pip install -e '.[dev]' --python .venv/bin/python
```

## 运行

stdio（mcpo / 本地 MCP 客户端）：

```bash
scientific-data-mcp
```

Streamable HTTP：

```bash
scientific-data-mcp --http --host 0.0.0.0 --port 8000
```

mcpo 配置示例（`config.json`）：

```json
{
  "mcpServers": {
    "scientific-data": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/xyonium/scientific-data-mcp", "scientific-data-mcp"],
      "env": {}
    }
  }
}
```

### 可选 key（不是必需）

```json
"env": {
  "NCBI_API_KEY": "免费申请，PubMed 限速 3 → 10 req/s",
  "NCBI_EMAIL": "you@example.com",
  "MATERIALS_PROJECT_API_KEY": "免费申请；不配则不注册材料工具",
  "BIOGRID_ACCESS_KEY": "免费申请；不配则 protein_interactions 的 biogrid source 不可用",
  "OPENFDA_API_KEY": "可选；只提额度，不配也能用",
  "BRENDA_EMAIL": "免费注册；不配则不注册酶工具",
  "BRENDA_PASSWORD": "BRENDA 登录密码；本机哈希后传 SOAP，不要提交"
}
```

申请步骤、各源是否有 key、BRENDA 注册步骤以及 M6 扩展源（NOAA / NASA）的入口见 **[docs/CREDENTIALS.md](./docs/CREDENTIALS.md)**。不配任何 key 时 34 个基础源全部可用（NCBI 系源无 key 时受共享限速、PubMed 3 → 10 req/s），MP/BRENDA 工具隐藏、BioGRID source 不可用。

## Docker

```bash
docker build -t scientific-data-mcp:dev .
docker run --rm -p 8000:8000 scientific-data-mcp:dev --http --host 0.0.0.0
```

### 用 Python 镜像 + 持久化 venv

[`docker/entrypoint-cached.sh`](./docker/entrypoint-cached.sh) 会创建持久化 venv，并按 PyPI 最新版本自动升级：

```yaml
  scientific-data-mcp:
    image: python:3.12-slim
    volumes:
      - /mnt/docker/mcpserver:/config
    environment:
      - MCP_ALLOWED_HOSTS=mcp.savorcare.com,mcp.savorcare.com:*
      # 其他 key 按需
    command: ["sh", "/config/scientific-data-mcp/entrypoint.sh"]
```

把脚本放到 `/mnt/docker/mcpserver/scientific-data-mcp/entrypoint.sh` 并 `chmod +x`。

- 不设 `SCIENTIFIC_DATA_MCP_VERSION`：**每次启动/重启**查一次 PyPI 最新版；有新版本就下载、安装、删除旧 wheelhouse。运行中不检查。
- 设 `SCIENTIFIC_DATA_MCP_VERSION=0.20.1`：固定版本，关闭自动更新。
- PyPI 不可达时：继续用已安装版本启动；全新环境且没有已安装版本时才会失败。
- 其他变量：`SCIENTIFIC_DATA_MCP_BASE`（默认 `/config/scientific-data-mcp`）、`SCIENTIFIC_DATA_MCP_HOST` / `SCIENTIFIC_DATA_MCP_PORT`（默认 `0.0.0.0:3003`）。

### 客户端连接地址（Docker 部署）

**客户端要填的是完整端点，不是站点根路径。** 线上（Traefik 反代在 `mcp.savorcare.com`）：

| 场景 | 客户端填的 URL |
|------|----------------|
| 经 Traefik / 公网（线上，推荐） | `https://mcp.savorcare.com/science/mcp` |
| 宿主机端口直连（已发布端口时） | `http://<host>:<port>/mcp` |
| 同 Docker 网络的其他容器 | `http://scientific-data-mcp:3003/mcp`，且该 Host 必须在 `MCP_ALLOWED_HOSTS` 里，否则 421 |

为什么是 `/science/mcp`：Traefik 用 `PathPrefix(/science)` 命中并 strip 掉 `/science`（middleware `science-strip`），容器内 FastMCP 的端点固定是 `/mcp`。所以：

- `POST https://mcp.savorcare.com/science/mcp` → `initialize` 200
- `POST https://mcp.savorcare.com/science` → 404 —— **这是正常现象，不是服务挂了**；Open WebUI 里会显示成 `connection failed`

对应的 Traefik 标签：

```yaml
labels:
  - traefik.enable=true
  - traefik.docker.network=reverse-proxy
  - traefik.http.routers.mcp-science.rule=Host(`mcp.savorcare.com`) && PathPrefix(`/science`)
  - traefik.http.routers.mcp-science.entrypoints=websecure
  - traefik.http.middlewares.science-strip.stripprefix.prefixes=/science
  - traefik.http.routers.mcp-science.middlewares=science-strip
```

部署后先手动确认端点活着（应返回 `event: message` + `serverInfo`）：

```bash
curl -sS -X POST https://mcp.savorcare.com/science/mcp \
  -H 'Content-Type: application/json' \
  -H 'Accept: application/json, text/event-stream' \
  -d '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"probe","version":"1"}}}'
```

Open WebUI 里的配置路径：**Admin Panel → Settings → Integrations → Tool Servers → `+` → MCP**（v0.9 之前同一页叫 External Tools）。

| 字段 | 值 |
|------|----|
| Type | `MCP`（**必须**；留在 `OpenAPI` 会去抓 `openapi.json`，报 404/406） |
| URL | `https://mcp.savorcare.com/science/mcp` —— 完整端点，OWUI 不会自动补 `/mcp`，也不会帮你拼 base + path |
| Auth Type | `None`（本服务免 key） |

点 **Verify Connection** 失败时 UI 只给一句 `Failed to create MCP client`：后端真正的原因记在 `log.debug`，默认 `INFO` 级别看不到。先看现成日志里的 `httpx2` 行，必要时加 `GLOBAL_LOG_LEVEL=DEBUG` 重启再看：

```bash
docker logs open-webui --since 10m | grep -E "httpx2|tool_servers"
# HTTP Request: POST https://mcp.savorcare.com/science "HTTP/1.1 404 Not Found"  ← URL 少了 /mcp
# POST /api/v1/configs/tool_servers/verify HTTP/1.1 400
```

连上后 `tools/list` 拿到 29 个工具（不配 MP / BRENDA key 时 27 个）。

## PyPI 发布

包名 **`scientific-data-mcp`**，已发布到 [PyPI](https://pypi.org/project/scientific-data-mcp/)。首次发布通过 trusted publishing 完成；之后 push `v*` tag 自动发布。

一次性配置（推荐 trusted publishing，免 API token）：

1. 注册 PyPI 账号并开启 2FA。
2. 打开 https://pypi.org/manage/account/publishing/ ，添加 **pending publisher**：
   - PyPI project name: `scientific-data-mcp`
   - Owner: `xyonium`
   - Repository: `scientific-data-mcp`
   - Workflow name: `publish.yml`
   - Environment: `pypi`
3. 仓库 Settings → Secrets and variables → Actions → Variables 新建 `PYPI_PUBLISH=true`。
4. 之后 push `v*` tag（或手动运行 `publish` workflow）即构建 sdist/wheel 并上传。

工作流在 [.github/workflows/publish.yml](./.github/workflows/publish.yml)：tag 触发时只有在 `PYPI_PUBLISH=true` 才发布，避免未配置时 CI 变红。首次上传会自动创建 PyPI 项目并占用这个名字。

## 数据源清单追踪

[docs/research/kdense-databases.json](./docs/research/kdense-databases.json) 是 [K-Dense scientific-agent-skills](https://github.com/K-Dense-AI/scientific-agent-skills) `database-lookup` 的数据库快照（当前 v1.8，80 库，2026-09-30 复核）。

```bash
python scripts/kdense_sources.py --check    # 与上游 diff
python scripts/kdense_sources.py --update   # 刷新快照
```

GitHub Action `kdense-sources` 每季度（1/4/7/10 月 1 日）自动扫描；上游新增或移除数据库时开 issue（已有 open issue 则追加评论）。

80 个库逐个的“已实现 / M6 / 归兄弟项目 / 不做”决定见 [docs/research/kdense-coverage.md](./docs/research/kdense-coverage.md)。

## 开发

```bash
pytest -q                 # hermetic（respx mock），0 egress
ruff check .
python scripts/live_smoke.py   # 真实打 33 个基础上游（Ensembl 不在 smoke；配 key 时 35 个，BRENDA 另加 1），人工跑
```

- 设计与决策：[`docs/superpowers/specs/`](./docs/superpowers/specs/)
- 实施计划：[`docs/superpowers/plans/`](./docs/superpowers/plans/)
- 工作记忆：[`docs/memory/MEMORY.md`](./docs/memory/MEMORY.md)
- 立项证据：[`docs/research/kimi-sources/`](./docs/research/kimi-sources/)
- 维护指南：[`AGENTS.md`](./AGENTS.md)

## License

MIT
