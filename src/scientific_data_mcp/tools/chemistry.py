"""Chemistry tools: PubChem/ChEBI/KEGG compounds and ChEMBL lookups."""

from __future__ import annotations

import re
from collections.abc import Callable
from urllib.parse import quote

from mcp.server.fastmcp import FastMCP

from ..errors import NotFound, ProviderError, tool_error
from ..providers.chembl import RESOURCES as CHEMBL_RESOURCES
from ..providers.pubchem import ID_TYPES, PROPERTY_MAP
from ..runtime import Service
from ._guard import guarded_tool, provider_error_payload

ToolMap = dict[str, Callable]

KINDS = ("search", "activities", "mechanisms")


def register(mcp: FastMCP, service: Service) -> ToolMap:
    pubchem = service.providers["pubchem"]
    chembl = service.providers["chembl"]
    chebi = service.providers["chebi"]
    kegg = service.providers["kegg"]

    @guarded_tool(mcp, name="compound", source="compound")
    async def compound(
        identifier: str,
        source: str = "pubchem",
        id_type: str = "name",
        properties: list[str] | None = None,
        limit: int = 5,
    ) -> dict:
        """Look up a compound across PubChem, ChEBI or KEGG.

        Pick `source`:

        - `pubchem` (default): returns at most 1 matching record with PubChem
          properties (CID, formula, molecular weight, IUPAC name, SMILES,
          InChIKey, XLogP, TPSA, H-bond counts, rotatable bonds, heavy atoms,
          charge, complexity, up to 20 synonyms). Pass `properties` to narrow
          the field set; unknown property names are rejected with the allowed
          list. `limit` is ignored for `pubchem`.
        - `chebi`: EBI ChEBI ontology (`chebi_id/name/description/synonyms/type`).
          A name is searched; an exact `CHEBI:15365` returns that term.
        - `kegg`: KEGG compound (`entry/names/formula/exact_mass/mol_weight/pathways`).
          Accepts a compound name or `C01405`. KEGG REST is free for academic
          use; commercial use requires a KEGG license.

        Returns a unified list envelope (`source`, `source_url`, `count`,
        `items`; misses return `count: 0`, `items: []`). Only upstream fields
        are returned; missing fields stay omitted and nothing is inferred or
        completed. Failures return an error dict (`error`, `source`) instead
        of raising.

        Args:
            identifier: Compound name or source id (PubChem name/CID/SMILES/InChIKey, ChEBI `CHEBI:...`, KEGG `C...`).
            source: "pubchem" (default), "chebi", or "kegg".
            id_type: PubChem only: "name" (default), "cid", "smiles", or "inchikey".
            properties: PubChem only: optional PubChem property names (default: all).
            limit: ChEBI/KEGG only: matches/records to return, 1-10 (default 5); ignored for PubChem.
        """
        source = source.strip().lower()
        if source not in ("pubchem", "chebi", "kegg"):
            return tool_error(
                f"invalid source: {source!r}",
                hint="use one of: pubchem, chebi, kegg",
                source="compound",
            )
        identifier = identifier.strip()
        if not identifier:
            return tool_error("identifier must not be empty", source=source)
        if source == "pubchem":
            if id_type not in ID_TYPES:
                return tool_error(
                    f"invalid id_type: {id_type!r}",
                    hint=f"use one of: {', '.join(ID_TYPES)}",
                    source="pubchem",
                )
        else:
            if id_type != "name":
                return tool_error(
                    f"id_type={id_type!r} is only supported for source='pubchem'",
                    hint="omit id_type or use source='pubchem'",
                    source=source,
                )
            if properties is not None:
                return tool_error(
                    "properties is only supported for source='pubchem'",
                    hint="omit properties or use source='pubchem'",
                    source=source,
                )
            if not 1 <= limit <= 10:
                return tool_error(f"limit must be 1-10, got {limit}", source=source)

        try:
            if source == "pubchem":
                record = await pubchem.compound(identifier, id_type, properties)
                return {
                    "source": "pubchem",
                    "source_url": f"https://pubchem.ncbi.nlm.nih.gov/compound/{record['cid']}",
                    "count": 1,
                    "items": [record],
                }
            if source == "chebi":
                if re.match(r"^CHEBI[:_]\d+$", identifier, re.IGNORECASE):
                    items = [await chebi.term(identifier)]
                    source_url = (
                        "https://www.ebi.ac.uk/chebi/searchId.do?"
                        f"chebiId={items[0]['chebi_id']}"
                    )
                else:
                    items = await chebi.search(identifier, limit)
                    source_url = "https://www.ebi.ac.uk/chebi/"
            else:
                items = await kegg.compound(identifier, limit)
                source_url = (
                    f"https://www.kegg.jp/entry/{identifier}"
                    if identifier.upper().startswith("C") and identifier[1:].isdigit()
                    else f"https://www.kegg.jp/kegg-bin/search?query={quote(identifier)}"
                )
        except NotFound:
            return {"source": source, "count": 0, "total": 0, "items": []}
        except ValueError as exc:
            hint = f"allowed: {', '.join(PROPERTY_MAP)}" if source == "pubchem" else None
            return tool_error(str(exc), hint=hint, source=source)
        except ProviderError as exc:
            return provider_error_payload(exc, source)
        return {
            "source": source,
            "source_url": source_url,
            "count": len(items),
            "items": items,
        }

    @guarded_tool(mcp, name="compound_similar", source="pubchem")
    async def compound_similar(
        smiles: str, threshold: int = 90, max_records: int = 20
    ) -> dict:
        """Find PubChem CIDs structurally similar to a SMILES string.

        Similarity is computed by PubChem (Tanimoto, threshold 0-100); this
        tool returns the CID list only and never invents structures. The query
        is submitted as a form body, so SMILES special characters are safe.

        Args:
            smiles: Query SMILES.
            threshold: Minimum similarity 0-100 (default 90).
            max_records: Maximum CIDs to return, 1-1000 (default 20).
        """
        if not 0 <= threshold <= 100:
            return tool_error(f"threshold must be 0-100, got {threshold}", source="pubchem")
        if not 1 <= max_records <= 1000:
            return tool_error(f"max_records must be 1-1000, got {max_records}", source="pubchem")
        try:
            cids = await pubchem.similar_cids(smiles, threshold, max_records)
        except ProviderError as exc:
            return provider_error_payload(exc, "pubchem")
        return {
            "source": "pubchem",
            "source_url": "https://pubchem.ncbi.nlm.nih.gov/search/",
            "count": len(cids),
            "items": [{"cid": cid} for cid in cids],
        }

    @guarded_tool(mcp, name="chembl_data", source="chembl")
    async def chembl_data(
        kind: str = "search",
        query: str | None = None,
        resource: str = "molecule",
        chembl_id: str | None = None,
        target_chembl_id: str | None = None,
        limit: int = 10,
        offset: int = 0,
    ) -> dict:
        """One entry point for ChEMBL text search, activities and mechanisms.

        Pick `kind`:

        - `search` (default): free-text search. Requires `query`; `resource`
          is "molecule", "target" or "assay".
        - `activities`: bioactivity rows. Pass exactly one of `chembl_id`
          (molecule) or `target_chembl_id`.
        - `mechanisms`: mechanism-of-action rows for one molecule. Requires
          `chembl_id`; mechanisms are attached to the salt form, so a free
          base can legitimately return an empty list.

        All kinds return a list envelope: `count`, `items`, plus `total` and
        `next_offset` for search/activities. Values are upstream standard
        type/value/units and pChEMBL; nothing is converted or normalized.
        Empty lists are true upstream answers, not errors.

        Args:
            kind: "search", "activities" or "mechanisms".
            query: Search text (kind=search).
            resource: "molecule", "target" or "assay" (kind=search).
            chembl_id: ChEMBL molecule id (activities/mechanisms).
            target_chembl_id: ChEMBL target id (kind=activities).
            limit: Rows per page, 1-100.
            offset: Rows to skip.
        """
        kind = kind.strip().lower()
        if kind not in KINDS:
            return tool_error(
                f"invalid kind: {kind!r}", hint=f"use one of: {', '.join(KINDS)}",
                source="chembl",
            )
        if not 1 <= limit <= 100:
            return tool_error(f"limit must be 1-100, got {limit}", source="chembl")
        if offset < 0:
            return tool_error(f"offset must be >= 0, got {offset}", source="chembl")

        if kind == "search":
            if resource not in CHEMBL_RESOURCES:
                return tool_error(
                    f"invalid resource: {resource!r}",
                    hint=f"use one of: {', '.join(CHEMBL_RESOURCES)}",
                    source="chembl",
                )
            if not query or not query.strip():
                return tool_error("query is required when kind='search'", source="chembl")
            try:
                page = await chembl.search(resource, query.strip(), limit, offset)
            except ProviderError as exc:
                return provider_error_payload(exc, "chembl")
            return {
                "source": "chembl",
                "source_url": f"https://www.ebi.ac.uk/chembl/g/#search_results/all/query={quote(query)}",
                "count": len(page["items"]),
                "total": page["total"],
                "items": page["items"],
                "next_offset": page["next_offset"],
            }

        if bool(chembl_id) == bool(target_chembl_id):
            return tool_error(
                "kind='activities' needs exactly one of chembl_id or target_chembl_id",
                source="chembl",
            )
        try:
            if kind == "activities":
                page = await chembl.activities(chembl_id, target_chembl_id, limit, offset)
                return {
                    "source": "chembl",
                    "source_url": (
                        f"https://www.ebi.ac.uk/chembl/compound_report_card/{chembl_id}/"
                        if chembl_id
                        else f"https://www.ebi.ac.uk/chembl/target_report_card/{target_chembl_id}/"
                    ),
                    "count": len(page["items"]),
                    "total": page["total"],
                    "items": page["items"],
                    "next_offset": page["next_offset"],
                }
            rows = await chembl.mechanisms(chembl_id)
        except ProviderError as exc:
            return provider_error_payload(exc, "chembl")
        return {
            "source": "chembl",
            "source_url": f"https://www.ebi.ac.uk/chembl/compound_report_card/{chembl_id}/",
            "count": len(rows),
            "items": rows,
        }

    return {
        "compound": compound,
        "compound_similar": compound_similar,
        "chembl_data": chembl_data,
    }
