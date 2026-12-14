# 项目记忆索引

> 从 Claude Code 的 per-project memory 迁移而来（2026-11-17）。DSH 不会自动加载 memory 目录，所以这里的笔记由 `AGENTS.md` 显式指引；改对应域之前先读。

- [kimi 五个科研源的裁决与端点](kimi-science-sources-verdicts.md) — pubchem/chembl/uniprot/pdb/pubmed 全是官方免 key 1:1 镜像；kimi 侧无需改动
- [发布管路 hatch-vcs](publishing-hatch-vcs.md) — 版本只来自 tag；硬编码 version + 打 tag = PyPI 静默丢包
- [密钥、环境与限速](secrets-and-quotas.md) — 零必需 key；NCBI/MP/BioGRID 可选；不读 .env
- [境外学术 API 的间歇性故障](flaky-upstream-apis.md) — SSL EOF / 挂起 / ChEMBL 9s，重试即恢复；必须带退避
- [工具描述纪律](tool-description-discipline.md) — 给人看的源列表不可删；反幻觉 docstring 是硬要求
- [与兄弟项目的边界](boundary-with-siblings.md) — paper-search 管文献检索/RAG，本项目管实体数据
- [从 Claude Code 迁到 DSH](dsh-migration.md) — 迁移做了什么、为什么、以后别再引入 .claude 依赖
- [Materials Project 的 key-gated 形态](materials-project-key-gate.md) — 无 key 不注册工具；key-gated 形态先例（后续 BioGRID 沿用）
- [K-Dense 数据源清单追踪](kdense-catalogue-tracking.md) — v1.8 仍 80 库；季度 Action + 快照 diff
- [2026-11-18 K-Dense 归属审计](kdense-catalogue-tracking.md) — finance 只补 SEC EDGAR；paper 的 USPTO 暂不加
- [WHO GHO 接入](who-gho.md) — 免 key OData；必须给指标代码，目录端点 504 不可用
- [上游漂移信号](upstream-drift-signal.md) — suspect_drift/contact_admin 的分类与纪律
- [工具面收敛 v0.4](tool-surface-v0.4.md) — 同类 I/O 合并，kind/by/source/aspect 切换；旧→新映射（含 v0.21.0）
- [BioGRID 接入](biogrid.md) — key-gated；dict 响应、满页才有 next_offset、401 是 auth
- [K-Dense 80 库逐源矩阵](../research/kdense-coverage.md) — K-Dense 32 / M6 32（外源另计：Rhea/M-CSA/UniChem/SABIO） / finance 12 / paper 1 / 暂缓 1 / 付费 2
- [STRING / openFDA / ClinicalTrials](string-openfda-clinicaltrials.md) — 三个免 key 源；openFDA 404 NOT_FOUND=空（v0.21.0 与 DailyMed 合并为 drug）；BioGRID 并入 protein_interactions
- [AlphaFold / Open Targets / Reactome](biology-sources.md) — 三个免 key 源；AlphaFold 并入 protein_record；Reactome 名称需剥 HTML
- [NCBI Gene / ClinVar / InterPro / QuickGO](genomics-annotations.md) — Gene/ClinVar 复用 NCBI key；ClinVar 分类在 germline_classification
- [HPO / GEO](hpo-geo.md) — HPO 表型术语；GEO 数据集；Ensembl/GTEx 仍不可达
- [KEGG / DailyMed](kegg-dailymed.md) — KEGG 学术许可（v0.21.0 并入 compound）；DailyMed 标签元数据（v0.21.0 并入 drug）；ChEBI/ZINC 暂缓
- [GDC / cBioPortal / GTEx](cancer-gtex.md) — 癌症研究目录 + GTEx 表达；MP 瞬时 403 非 key 失效
- [Ensembl REST 暂停探测](ensembl-rest-access.md) — 疑似突发/403 重试导致节点被 WAF 封；不探测、不重试、不换 IP
- [Ensembl 接入](ensembl.md) — 严格 1 请求/次、5s、无重试；并入 gene_record(kind=ensembl)
- [ChEBI / BindingDB](chebi-bindingdb.md) — ChEBI 走 OLS4（v0.21.0 并入 compound）；BindingDB 响应 key 拼写特殊
- [GWAS Catalog / Monarch](gwas-monarch.md) — GWAS 旧 API 410，走 v2；Monarch 基因-疾病用 Causal 类别
- [ClinPGx](clinpgx.md) — summaryAnnotation；COD/ZINC 访问受阻暂缓
- [COD](cod.md) — 实验晶体结构；主站间歇超时，主站→英国→西班牙 fallback
- [BRENDA](brenda.md) — 酶动力学；SOAP + 免费注册；key-gated（v0.21.0 工具名 enzyme_brenda）
- [Rhea / M-CSA](rhea-mcsa.md) — 酶反应/催化机制（v0.21.0 与 SABIO-RK 合并为 enzyme）
- [UniChem / SABIO-RK](unichem-sabio.md) — 化合物 ID 映射（compound_map）+ 带条件动力学（enzyme aspect=kinetics）；SABIO 新 export API
