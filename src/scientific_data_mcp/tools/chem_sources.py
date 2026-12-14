"""Additional chemistry sources: DailyMed labels, BindingDB, COD, and UniChem."""

from __future__ import annotations

import re
from collections.abc import Callable
from urllib.parse import quote

from mcp.server.fastmcp import FastMCP

from ..errors import ProviderError, tool_error
from ..runtime import Service
from ._guard import guarded_tool, provider_error_payload

ToolMap = dict[str, Callable]


def register(mcp: FastMCP, service: Service) -> ToolMap:
    dailymed = service.providers["dailymed"]
    bindingdb = service.providers["bindingdb"]
    cod = service.providers["cod"]
    unichem = service.providers["unichem"]

    @guarded_tool(mcp, name="dailymed", source="dailymed")
    async def dailymed_tool(query: str, limit: int = 5) -> dict:
        """Search DailyMed drug labels by drug name.

        `query` is a drug name ("aspirin"); returns SPL set ids, titles,
        published dates and SPL versions. DailyMed is NLM's official label
        repository; this is metadata search only (no full label text).
        Only upstream fields are returned; missing fields are omitted,
        nothing is inferred or completed. Failures return an error dict
        (`error`, `source`).

        Args:
            query: Drug name.
            limit: Labels to return, 1-20 (default 5).
        """
        if not query.strip():
            return tool_error("query must not be empty", source="dailymed")
        if not 1 <= limit <= 20:
            return tool_error(f"limit must be 1-20, got {limit}", source="dailymed")
        try:
            page = await dailymed.search(query.strip(), limit)
        except ProviderError as exc:
            return provider_error_payload(exc, "dailymed")
        return {
            "source": "dailymed",
            "source_url": (
                "https://dailymed.nlm.nih.gov/dailymed/search.cfm"
                f"?labeltype=all&query={quote(query.strip())}"
            ),
            "count": len(page["items"]),
            "total": page["total"],
            "items": page["items"],
        }

    @guarded_tool(mcp, name="bindingdb_ligands", source="bindingdb")
    async def bindingdb_ligands(
        uniprot: str, cutoff_nm: float = 10000, limit: int = 20
    ) -> dict:
        """Fetch BindingDB ligands/affinities for a UniProt target.

        `uniprot` is a UniProt accession ("P35355"); `cutoff_nm` filters
        affinities (nM, default 10000). Returns monomer id, SMILES, affinity
        type and value. BindingDB is free/keyless; keep calls to ~1/s. Only
        upstream fields are returned; missing fields are omitted, nothing is
        inferred or completed. Failures return an error dict (`error`,
        `source`).

        Args:
            uniprot: UniProt accession.
            cutoff_nm: Affinity cutoff in nM (default 10000).
            limit: Ligand rows to return, 1-100 (default 20).
        """
        if not uniprot.strip():
            return tool_error("uniprot must not be empty", source="bindingdb")
        if not 0.001 <= cutoff_nm <= 1_000_000:
            return tool_error(f"cutoff_nm out of range: {cutoff_nm}", source="bindingdb")
        if not 1 <= limit <= 100:
            return tool_error(f"limit must be 1-100, got {limit}", source="bindingdb")
        try:
            page = await bindingdb.ligands(uniprot.strip(), cutoff_nm, limit)
        except ProviderError as exc:
            return provider_error_payload(exc, "bindingdb")
        return {
            "source": "bindingdb",
            "source_url": f"https://bindingdb.org/rwd/bind/BindingDB.jsp?uniprot={uniprot.strip()}",
            "count": len(page["items"]),
            "total": page["total"],
            "items": page["items"],
        }

    @guarded_tool(mcp, name="cod_crystals", source="cod")
    async def cod_crystals(
        cod_id: str = "",
        formula: str = "",
        elements: str = "",
        text: str = "",
        limit: int = 10,
    ) -> dict:
        """Search experimental crystal structures in the COD.

        Provide exactly one filter: `cod_id` (e.g. "1526463"), `formula`
        ("Fe2 O3" or "Fe2O3"), `elements` (comma/space list, e.g. "Fe,O") or
        `text`. Returns COD id, formula, chemical/mineral name, title,
        authors, journal/year, DOI, space group and unit cell. COD is
        experimental data (complements Materials Project's DFT data); a
        mirror may lag the main site. Only upstream fields are returned;
        missing fields omitted, nothing is inferred or completed. Failures
        return an error dict.

        Args:
            cod_id: Exact COD entry id.
            formula: COD formula (spaces between element groups).
            elements: Comma/space separated elements.
            text: Free-text search (title/author/journal).
            limit: Entries to return, 1-50 (default 10).
        """
        filters = [x for x in (cod_id.strip(), formula.strip(), elements.strip(), text.strip()) if x]
        if len(filters) != 1:
            return tool_error(
                "provide exactly one of cod_id, formula, elements, text",
                source="cod",
            )
        if not 1 <= limit <= 50:
            return tool_error(f"limit must be 1-50, got {limit}", source="cod")
        params: dict[str, str] = {}
        if cod_id.strip():
            params["id"] = cod_id.strip()
        elif formula.strip():
            normalized = re.sub(r"(?<=[0-9])(?=[A-Z])", " ", formula.strip())
            params["formula"] = normalized
        elif elements.strip():
            parts = [p for p in re.split(r"[,;\s]+", elements.strip()) if p]
            if not 1 <= len(parts) <= 5:
                return tool_error("elements accepts 1-5 element symbols", source="cod")
            for i, part in enumerate(parts, 1):
                params[f"el{i}"] = part
        else:
            params["text"] = text.strip()
        try:
            result = await cod.search(params)
        except ProviderError as exc:
            return provider_error_payload(exc, "cod")
        items = [cod.normalize(row) for row in result["items"][:limit]]
        host = result["host"]
        source_url = f"{host}/{cod_id.strip()}.html" if cod_id.strip() else f"{host}/"
        return {
            "source": "cod",
            "source_url": source_url,
            "via_mirror": result["via_mirror"],
            "count": len(items),
            "items": items,
        }

    @guarded_tool(mcp, name="compound_map", source="unichem")
    async def compound_map(inchikey: str, limit: int = 20) -> dict:
        """Map an InChIKey to compound ids across UniChem sources.

        `inchikey` is a standard 27-character InChIKey (e.g.
        "BSYNRYMUTXBXSQ-UHFFFAOYSA-N"). Returns each source (ChEMBL, ChEBI,
        PubChem, DrugBank, ...), its compound ids and record URL. UniChem is
        an EBI cross-reference hub; it does not add new chemistry, only
        identity mapping. Only upstream fields are returned; missing fields
        omitted, nothing is inferred. Failures return an error dict.

        Args:
            inchikey: 27-character InChIKey.
            limit: Sources to return, 1-50 (default 20).
        """
        if not 1 <= limit <= 50:
            return tool_error(f"limit must be 1-50, got {limit}", source="unichem")
        try:
            items = await unichem.map_inchikey(inchikey.strip(), limit)
        except ValueError as exc:
            return tool_error(str(exc), source="unichem")
        except ProviderError as exc:
            return provider_error_payload(exc, "unichem")
        return {
            "source": "unichem",
            "source_url": f"https://www.ebi.ac.uk/unichem/compoundsources?type=inchikey&compound={inchikey.strip()}",
            "count": len(items),
            "items": items,
        }

    return {
        "dailymed": dailymed_tool,
        "bindingdb_ligands": bindingdb_ligands,
        "cod_crystals": cod_crystals,
        "compound_map": compound_map,
    }
