"""Live smoke test: one real call per tool against the upstream APIs.

Not part of CI and not run by pytest (it makes real network calls). Run it
manually, ideally once or twice per session:

    python scripts/live_smoke.py

Exit code 0 only when every enabled tool returns a payload without an "error" key
and satisfies its expectation.
"""

from __future__ import annotations

import asyncio
import os
import sys
import time

from mcp.server.fastmcp import FastMCP

from scientific_data_mcp.config import Settings
from scientific_data_mcp.runtime import build_service
from scientific_data_mcp.tools import register_all

CASES: list[tuple[str, dict, dict]] = [
    ("compound", {"identifier": "aspirin"}, {"min_total": 1}),
    ("compound", {"identifier": "aspirin", "source": "chebi"}, {"min_total": 1}),
    ("compound", {"identifier": "aspirin", "source": "kegg"}, {"min_total": 1}),
    (
        "compound_similar",
        {"smiles": "CC(=O)Oc1ccccc1C(=O)O", "threshold": 95, "max_records": 3},
        {},
    ),
    ("chembl_data", {"kind": "search", "query": "imatinib", "limit": 2}, {}),
    ("chembl_data", {"kind": "activities", "chembl_id": "CHEMBL941", "limit": 2}, {}),
    ("chembl_data", {"kind": "mechanisms", "chembl_id": "CHEMBL1642"}, {}),
    ("protein_record", {"kind": "uniprot", "identifier": "P05067"}, {}),
    ("protein_record", {"kind": "pdb", "identifier": "4HHB"}, {}),
    ("protein_search", {"kind": "uniprot", "query": "gene:APP AND organism_id:9606", "size": 2}, {}),
    ("protein_search", {"kind": "pdb", "query": "hemoglobin", "size": 2}, {}),
    ("protein_map_ids", {"from_db": "UniProtKB_AC-ID", "to_db": "PDB", "ids": "P04637"}, {}),
    ("pubmed_record", {"pmid": "23903748"}, {}),
    ("who_data", {"indicator": "WHOSIS_000001", "country": "CHN", "year": 2022, "limit": 2}, {}),
    ("protein_interactions", {"genes": "TP53", "source": "string", "limit": 2}, {}),
    ("drug", {"query": "advil", "aspect": "label"}, {"min_total": 1}),
    ("drug", {"query": "advil", "aspect": "label", "source": "dailymed"}, {"min_total": 1}),
    ("clinical_trials", {"query": "pembrolizumab", "limit": 1}, {}),
    ("protein_record", {"kind": "alphafold", "identifier": "P04637"}, {}),
    ("opentargets", {"query": "TP53", "entity": "target", "limit": 2}, {}),
    ("pathways", {"query": "TP53", "limit": 2}, {}),
    ("gene_record", {"identifier": "TP53", "organism": 9606}, {}),
    ("clinvar", {"query": "BRCA1[gene] AND pathogenic[clinical_significance]", "limit": 2}, {}),
    ("protein_annotations", {"identifier": "P04637", "source": "interpro", "limit": 2}, {}),
    ("protein_annotations", {"identifier": "P04637", "source": "quickgo", "limit": 2}, {}),
    ("phenotypes", {"query": "seizure", "limit": 2}, {}),
    ("geo_datasets", {"query": "TP53", "limit": 2}, {}),
    ("cancer_studies", {"query": "breast", "source": "gdc", "limit": 2}, {}),
    ("cancer_studies", {"query": "breast", "source": "cbioportal", "limit": 2}, {}),
    ("gene_expression", {"gene_id": "ENSG00000141510", "limit": 2}, {}),
    ("bindingdb_ligands", {"uniprot": "P35355", "cutoff_nm": 1000, "limit": 2}, {}),
    ("gwas_associations", {"query": "rs7412", "limit": 2}, {}),
    ("monarch_associations", {"entity": "HGNC:3603", "limit": 2}, {}),
    ("clinpgx", {"gene": "CYP2C19", "drug": "clopidogrel", "limit": 2}, {}),
    ("cod_crystals", {"cod_id": "1526463", "limit": 1}, {}),
    ("enzyme", {"query": "1.1.1.1", "aspect": "reactions", "limit": 2}, {"min_total": 1}),
    ("enzyme", {"query": "1.1.1.1", "aspect": "mechanism", "limit": 1}, {}),
    ("compound_map", {"inchikey": "BSYNRYMUTXBXSQ-UHFFFAOYSA-N", "limit": 2}, {}),
    ("enzyme", {"query": "1.1.1.1", "aspect": "kinetics", "limit": 2}, {}),
]

if os.environ.get("BIOGRID_ACCESS_KEY", "").strip():
    CASES += [
        ("protein_interactions", {"genes": "TP53", "source": "biogrid", "limit": 2}, {})
    ]

if os.environ.get("MATERIALS_PROJECT_API_KEY", "").strip():
    CASES += [
        ("material", {"by": "id", "query": "mp-149"}, {}),
        ("material", {"by": "formula", "query": "SiO2", "limit": 2}, {}),
    ]

if os.environ.get("BRENDA_EMAIL", "").strip() and os.environ.get("BRENDA_PASSWORD", "").strip():
    CASES += [
        ("enzyme_brenda", {"enzyme": "1.1.1.1", "kind": "km", "limit": 2}, {}),
    ]


def _expect_failure(result: dict, expect: dict) -> str | None:
    if "min_total" in expect:
        total = result.get("total")
        actual = (
            total
            if isinstance(total, int) and not isinstance(total, bool)
            else result.get("count", 0)
        )
        if not isinstance(actual, int) or isinstance(actual, bool) or actual < expect["min_total"]:
            return f"expected total/count >= {expect['min_total']}, got {actual}"
    return None


def _summarize(result: dict) -> str:
    if "error" in result:
        return f"ERROR: {result['error']}"
    if "record" in result:
        keys = ", ".join(list(result["record"])[:5])
        return f"record[{keys}]"
    if "count" in result:
        return f"count={result['count']}"
    if "total" in result:
        return f"total={result['total']}"
    return "ok"


async def main() -> int:
    service = build_service(Settings.from_env())
    tools = register_all(FastMCP("live-smoke"), service)
    failures = 0
    try:
        for name, kwargs, expect in CASES:
            started = time.monotonic()
            try:
                result = await tools[name](**kwargs)
            except Exception as exc:  # noqa: BLE001 - smoke harness must keep going
                result = {"error": f"{type(exc).__name__}: {exc}"}
            elapsed = time.monotonic() - started
            try:
                expect_err = None if "error" in result else _expect_failure(result, expect)
            except Exception as exc:  # noqa: BLE001 - smoke harness must keep going
                expect_err = f"{type(exc).__name__}: {exc}"
            status = "FAIL" if ("error" in result or expect_err is not None) else "PASS"
            if status == "FAIL":
                failures += 1
            summary = _summarize(result) if expect_err is None else f"{_summarize(result)} ({expect_err})"
            print(f"{status}  {name:<28} {elapsed:6.2f}s  {summary}")
    finally:
        await service.aclose()
    print(f"\n{len(CASES) - failures}/{len(CASES)} passed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
