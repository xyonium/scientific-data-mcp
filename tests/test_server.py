from __future__ import annotations

import re
from pathlib import Path

from scientific_data_mcp.server import build_server

EXPECTED_TOOLS = {
    "compound",
    "compound_similar",
    "compound_map",
    "chembl_data",
    "bindingdb_ligands",
    "protein_record",
    "protein_search",
    "protein_map_ids",
    "protein_annotations",
    "protein_interactions",
    "gene_record",
    "gene_expression",
    "clinvar",
    "geo_datasets",
    "cancer_studies",
    "opentargets",
    "phenotypes",
    "gwas_associations",
    "monarch_associations",
    "clinpgx",
    "pathways",
    "enzyme",
    "pubmed_record",
    "clinical_trials",
    "who_data",
    "drug",
    "cod_crystals",
}


MATERIALS_TOOLS = {"material"}
BRENDA_TOOLS = {"enzyme_brenda"}


async def test_server_exposes_exactly_the_base_tools():
    mcp = build_server()
    assert {tool.name for tool in await mcp.list_tools()} == EXPECTED_TOOLS


async def test_server_adds_materials_tools_when_a_key_is_configured():
    from scientific_data_mcp.config import Settings
    from scientific_data_mcp.runtime import build_service

    mcp = build_server(build_service(Settings(materials_project_api_key="k")))
    names = {tool.name for tool in await mcp.list_tools()}
    assert names == EXPECTED_TOOLS | MATERIALS_TOOLS


async def test_guarded_tools_keep_their_input_schema():
    mcp = build_server()
    tools = {tool.name: tool for tool in await mcp.list_tools()}

    compound_schema = tools["compound"].inputSchema
    assert {"identifier", "source", "id_type", "properties", "limit"} <= set(
        compound_schema["properties"]
    )
    assert compound_schema["required"] == ["identifier"]

    enzyme_schema = tools["enzyme"].inputSchema
    assert {"query", "aspect", "limit", "page"} <= set(enzyme_schema["properties"])
    assert enzyme_schema["required"] == ["query"]

    drug_schema = tools["drug"].inputSchema
    assert {"query", "aspect", "source", "limit", "skip"} <= set(
        drug_schema["properties"]
    )
    assert drug_schema["required"] == ["query"]


async def test_biogrid_key_does_not_add_a_tool():
    from scientific_data_mcp.config import Settings
    from scientific_data_mcp.runtime import build_service

    mcp = build_server(build_service(Settings(biogrid_access_key="k")))
    assert {tool.name for tool in await mcp.list_tools()} == EXPECTED_TOOLS


async def test_server_adds_both_key_gated_tools():
    from scientific_data_mcp.config import Settings
    from scientific_data_mcp.runtime import build_service

    service = build_service(
        Settings(materials_project_api_key="m", biogrid_access_key="b")
    )
    names = {tool.name for tool in await build_server(service).list_tools()}
    assert names == EXPECTED_TOOLS | MATERIALS_TOOLS


async def test_openfda_key_does_not_add_a_tool():
    from scientific_data_mcp.config import Settings
    from scientific_data_mcp.runtime import build_service

    mcp = build_server(build_service(Settings(openfda_api_key="k")))
    assert {tool.name for tool in await mcp.list_tools()} == EXPECTED_TOOLS


async def test_brenda_key_adds_a_tool():
    from scientific_data_mcp.config import Settings
    from scientific_data_mcp.runtime import build_service

    service = build_service(
        Settings(brenda_email="j.doe@example.edu", brenda_password="secret")
    )
    names = {tool.name for tool in await build_server(service).list_tools()}
    assert names == EXPECTED_TOOLS | BRENDA_TOOLS


async def test_readme_tool_table_matches_registered_tools():
    readme = Path("README.md").read_text(encoding="utf-8")
    # 只匹配「工具表」的行：| `tool_name` | 源 | ...；覆盖表/改名对照表都不长这样
    names = set(re.findall(r"^\| `([a-z_]+)` \|", readme, re.M))
    assert names == EXPECTED_TOOLS | MATERIALS_TOOLS | BRENDA_TOOLS
