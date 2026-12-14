"""Enzyme tools: Rhea/M-CSA/SABIO-RK (`enzyme`) and BRENDA (`enzyme_brenda`, key-gated SOAP)."""

from __future__ import annotations

import re
from collections.abc import Callable

from mcp.server.fastmcp import FastMCP

from ..errors import ProviderError, tool_error
from ..runtime import Service
from ._guard import guarded_tool, provider_error_payload

ToolMap = dict[str, Callable]

_EC = re.compile(r"^\d+\.\d+\.\d+\.(?:\d+|n\d+)$", re.IGNORECASE)
_UNIPROT = re.compile(
    r"^(?:[OPQ][0-9][A-Z0-9]{3}[0-9]|[A-NR-Z][0-9](?:[A-Z][A-Z0-9]{2}[0-9]){1,2})$",
    re.IGNORECASE,
)
_NUMERIC = re.compile(r"^[0-9]+$")
_ASPECTS = {"reactions": "rhea", "mechanism": "mcsa", "kinetics": "sabio"}
_KINDS = ("km", "kcat", "ki", "kcat_km", "substrates", "names", "engineering")


def _mcsa_params(q: str) -> dict[str, str] | None:
    """Dispatch an M-CSA query string to EC, numeric M-CSA id, or UniProt filter."""
    if _EC.match(q):
        return {"entries.reactions.ecs.codes": q}
    if _NUMERIC.match(q):
        return {"entries.mcsa_ids": q}
    if _UNIPROT.match(q):
        return {"entries.proteins.sequences.uniprot_ids": q.upper()}
    return None


def register(mcp: FastMCP, service: Service) -> ToolMap:
    tools: ToolMap = {}
    rhea = service.providers.get("rhea")
    mcsa = service.providers.get("mcsa")
    brenda = service.providers.get("brenda")
    sabio = service.providers.get("sabio")

    if any((rhea, mcsa, sabio)):

        @guarded_tool(mcp, name="enzyme", source="enzyme")
        async def enzyme(
            query: str, aspect: str = "reactions", limit: int = 10, page: int = 1
        ) -> dict:
            """Look up enzyme reactions, catalytic mechanisms, or kinetics.

            Select `aspect`:

            - `reactions` (default, Rhea): expert-curated biochemical reactions.
              `query` can be an EC number ("1.1.1.1"), a ChEBI id, a reaction
              participant name, or a Rhea id. Returns Rhea id, equation,
              approval status, comment, balanced/transport flags (`limit` 1-50,
              `page` ignored).
            - `mechanism` (M-CSA): hand-curated catalytic mechanisms and active-site
              residues. `query` is dispatched automatically as an EC number
              ("1.1.1.1"), numeric M-CSA id ("255"), or UniProt accession
              ("P00334"). Returns enzyme name, EC numbers, reference UniProt,
              mechanism description, reaction participants, and catalytic residues
              with their roles/PDB chain (`limit` 1-20, `page` ignored).
            - `kinetics` (SABIO-RK): kinetic law entries by full EC number
              ("1.1.1.1"). Returns kinetic parameters (kcat, Km, Ki, kcat/Km...),
              units, organism, enzyme/mutant, reaction equation,
              pH/temperature/buffer, and PubMed reference (`limit` 1-50,
              1-based `page` with `next_page`). Complements `enzyme_brenda`
              with experimental conditions.

            Only upstream fields are returned; missing fields are omitted and
            nothing is inferred or completed. Empty results return `count: 0`
            with an empty `items` list. Failures return an error dict (`error`,
            `source`) instead of raising.

            Args:
                query: EC/ChEBI/compound/Rhea id (`reactions`); EC/M-CSA id/UniProt (`mechanism`); full EC (`kinetics`).
                aspect: One of "reactions" (default), "mechanism", or "kinetics".
                limit: Entries to return: 1-50 for reactions/kinetics, 1-20 for mechanism (default 10).
                page: 1-based page for `aspect="kinetics"` only (default 1; ignored otherwise).
            """
            aspect_norm = aspect.strip().lower()
            source = _ASPECTS.get(aspect_norm)
            if source is None:
                return tool_error(
                    f"invalid aspect: {aspect!r}",
                    hint=f"use one of: {', '.join(_ASPECTS)}",
                    source="enzyme",
                )
            q = query.strip()
            if not q:
                return tool_error("query must not be empty", source=source)
            max_limit = 20 if aspect_norm == "mechanism" else 50
            if not 1 <= limit <= max_limit:
                return tool_error(
                    f"limit must be 1-{max_limit}, got {limit}", source=source
                )

            if aspect_norm == "reactions":
                if rhea is None:
                    return tool_error("rhea provider is not configured", source="rhea")
                try:
                    result = await rhea.search(q, limit)
                except ProviderError as exc:
                    return provider_error_payload(exc, "rhea")
                items = result["items"][:limit]
                return {
                    "source": "rhea",
                    "aspect": "reactions",
                    "source_url": "https://www.rhea-db.org/",
                    "count": len(items),
                    "total": result["total"],
                    "items": items,
                }

            if aspect_norm == "mechanism":
                if mcsa is None:
                    return tool_error("mcsa provider is not configured", source="mcsa")
                params = _mcsa_params(q)
                if params is None:
                    return tool_error(
                        f"query {q!r} is not a valid EC number, M-CSA id, or UniProt accession",
                        hint=(
                            'for aspect="mechanism", pass an EC number ("1.1.1.1"), '
                            'numeric M-CSA id ("255"), or UniProt accession ("P00334")'
                        ),
                        source="mcsa",
                    )
                try:
                    result = await mcsa.entries(params, limit)
                except ProviderError as exc:
                    return provider_error_payload(exc, "mcsa")
                return {
                    "source": "mcsa",
                    "aspect": "mechanism",
                    "source_url": "https://www.ebi.ac.uk/thornton-srv/m-csa/",
                    "count": len(result["items"]),
                    "total": result["total"],
                    "items": result["items"],
                }

            if sabio is None:
                return tool_error("sabio provider is not configured", source="sabio")
            if not _EC.match(q):
                return tool_error(
                    f"invalid EC number: {q!r}",
                    hint='use a full EC number such as "1.1.1.1"',
                    source="sabio",
                )
            if not 1 <= page <= 10_000:
                return tool_error(f"page out of range: {page}", source="sabio")
            try:
                result = await sabio.kinetics(q, page, limit)
            except ProviderError as exc:
                return provider_error_payload(exc, "sabio")
            total = result["total"]
            next_page = page + 1 if page * result["page_size"] < total else None
            return {
                "source": "sabio",
                "aspect": "kinetics",
                "source_url": f"https://sabiork.h-its.org/ui/search?q=ecnumber:{q}",
                "count": len(result["items"]),
                "total": total,
                "next_page": next_page,
                "items": result["items"],
            }

        tools["enzyme"] = enzyme

    if brenda is not None:

        @guarded_tool(mcp, name="enzyme_brenda", source="brenda")
        async def enzyme_brenda(
            enzyme: str, kind: str = "km", organism: str = "", limit: int = 20
        ) -> dict:
            """Fetch BRENDA enzyme data by EC number (requires registration).

            `enzyme` is a full EC number ("1.1.1.1"). `kind` selects:

            - `km`: Michaelis constants with substrate, commentary, literature
            - `kcat`: turnover numbers
            - `ki`: inhibition constants with inhibitor
            - `kcat_km`: catalytic efficiency entries
            - `substrates`: substrates/products and reversibility
            - `names`: enzyme names/synonyms
            - `engineering`: protein variants/engineering entries

            `organism` optionally filters by scientific name. BRENDA SOAP
            allows at most 1 request/second; this tool never retries. Only
            upstream fields are returned; missing fields omitted, nothing is
            inferred. Failures return an error dict (`error`, `source`).

            Args:
                enzyme: Full EC number, e.g. "1.1.1.1".
                kind: One of km, kcat, ki, kcat_km, substrates, names, engineering.
                organism: Optional organism scientific name.
                limit: Rows to return, 1-100 (default 20).
            """
            kind = kind.strip().lower()
            if kind not in _KINDS:
                return tool_error(
                    f"invalid kind: {kind!r}",
                    hint=f"use one of: {', '.join(_KINDS)}",
                    source="brenda",
                )
            ec = enzyme.strip()
            if not _EC.match(ec):
                return tool_error(
                    f"invalid EC number: {ec!r}",
                    hint='use a full EC number such as "1.1.1.1"',
                    source="brenda",
                )
            if not 1 <= limit <= 100:
                return tool_error(f"limit must be 1-100, got {limit}", source="brenda")
            try:
                items = await brenda.query(kind, ec, organism.strip())
            except ProviderError as exc:
                return provider_error_payload(exc, "brenda")
            return {
                "source": "brenda",
                "source_url": f"https://www.brenda-enzymes.org/enzyme.php?ecno={ec}",
                "count": len(items[:limit]),
                "total": len(items),
                "items": items[:limit],
            }

        tools["enzyme_brenda"] = enzyme_brenda

    return tools
