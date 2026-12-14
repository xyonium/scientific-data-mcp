"""Clinical/regulatory tools: openFDA, DailyMed and ClinicalTrials.gov."""

from __future__ import annotations

from collections.abc import Callable
from urllib.parse import quote

from mcp.server.fastmcp import FastMCP

from ..errors import ProviderError, tool_error
from ..runtime import Service
from ._guard import guarded_tool, provider_error_payload

ToolMap = dict[str, Callable]

DRUG_ASPECTS = {
    "label": "drug/label",
    "adverse_event": "drug/event",
    "enforcement": "drug/enforcement",
}
DRUG_SOURCES = ("auto", "openfda", "dailymed")


def _dailymed_url(query: str) -> str:
    return (
        "https://dailymed.nlm.nih.gov/dailymed/search.cfm"
        f"?labeltype=all&query={quote(query)}"
    )


def register(mcp: FastMCP, service: Service) -> ToolMap:
    openfda = service.providers["openfda"]
    dailymed = service.providers["dailymed"]
    clinicaltrials = service.providers["clinicaltrials"]

    @guarded_tool(mcp, name="drug", source="drug")
    async def drug(
        query: str,
        aspect: str = "label",
        source: str = "auto",
        limit: int = 3,
        skip: int = 0,
    ) -> dict:
        """Search drug labels, adverse events or enforcement reports (openFDA and DailyMed).

        Pick `aspect`:
        - `label` (default): openFDA `drug/label` (falls back to DailyMed SPL
          label metadata on empty plain-name queries when `source="auto"` and
          `skip=0`). If `query` contains `:`, it is passed verbatim as an
          openFDA search expression (no fallback); otherwise it is treated as
          a drug name and expanded to an OR query across brand, generic and
          substance names.
        - `adverse_event`: openFDA `drug/event` (pass a fielded expression,
          e.g. `patient.drug.medicinalproduct:"ibuprofen"`).
        - `enforcement`: openFDA `drug/enforcement` (e.g.
          `reason_for_recall:"contamination"`).

        Pick `source`:
        - `auto` (default): query openFDA; fall back to DailyMed only when
          `aspect="label"`, `query` has no `:`, `skip == 0`, and openFDA
          succeeds with `total == 0` (adds `fallback_from: "openfda"`).
        - `openfda`: query openFDA only (optional `OPENFDA_API_KEY` raises
          rate limits).
        - `dailymed`: query DailyMed SPL metadata only (requires
          `aspect="label"`, a plain drug name without `:`, and `skip == 0`).

        Records from openFDA can be large (~10 KB per label), so default
        `limit` is 3 (range 1-10). `skip` (0-1000) is openFDA-only. Only
        upstream fields are returned; missing fields are omitted and nothing
        is inferred or completed. No matches are a normal `count: 0`, not an
        error; failures return an error dict (`error`, `source`) instead of
        raising.

        Args:
            query: Drug name (for `label`) or fielded openFDA search expression.
            aspect: "label" (default), "adverse_event", or "enforcement".
            source: "auto" (default), "openfda", or "dailymed".
            limit: Records to return, 1-10 (default 3).
            skip: openFDA records to skip, 0-1000 (default 0).
        """
        aspect = aspect.strip().lower()
        if aspect not in DRUG_ASPECTS:
            return tool_error(
                f"invalid aspect: {aspect!r}",
                hint=f"use one of: {', '.join(DRUG_ASPECTS)}",
                source="drug",
            )
        source = source.strip().lower()
        if source not in DRUG_SOURCES:
            return tool_error(
                f"invalid source: {source!r}",
                hint=f"use one of: {', '.join(DRUG_SOURCES)}",
                source="drug",
            )
        err_source = source if source in ("openfda", "dailymed") else "openfda"
        q = query.strip()
        if not q:
            return tool_error("query must not be empty", source=err_source)
        if not 1 <= limit <= 10:
            return tool_error(f"limit must be 1-10, got {limit}", source=err_source)
        if source == "dailymed" and skip > 0:
            return tool_error(
                "source='dailymed' does not support skip pagination",
                hint="DailyMed does not support skip > 0; omit skip or use openFDA.",
                source="dailymed",
            )
        if not 0 <= skip <= 1000:
            return tool_error(f"skip must be 0-1000, got {skip}", source=err_source)

        if source == "dailymed":
            if aspect != "label":
                return tool_error(
                    f"source='dailymed' does not support aspect={aspect!r}",
                    hint="DailyMed only provides drug label metadata; use source='openfda' or 'auto'.",
                    source="dailymed",
                )
            if ":" in q:
                return tool_error(
                    "source='dailymed' does not support fielded queries with ':'",
                    hint="DailyMed only accepts a plain drug name without ':'.",
                    source="dailymed",
                )
            try:
                page = await dailymed.search(q, limit)
            except ProviderError as exc:
                return provider_error_payload(exc, "dailymed")
            return {
                "source": "dailymed",
                "source_url": _dailymed_url(q),
                "count": len(page["items"]),
                "total": page["total"],
                "items": page["items"],
            }

        endpoint = DRUG_ASPECTS[aspect]
        is_plain_label = aspect == "label" and ":" not in q
        if is_plain_label:
            escaped_q = q.replace("\\", "\\\\").replace('"', '\\"')
            fda_query = (
                f'openfda.brand_name:"{escaped_q}"+OR+'
                f'openfda.generic_name:"{escaped_q}"+OR+'
                f'openfda.substance_name:"{escaped_q}"'
            )
        else:
            fda_query = q
        try:
            page = await openfda.search(endpoint, fda_query, limit, skip)
        except ProviderError as exc:
            return provider_error_payload(exc, "openfda")

        if source == "auto" and is_plain_label and skip == 0 and page["total"] == 0:
            try:
                dm_page = await dailymed.search(q, limit)
            except ProviderError as exc:
                return provider_error_payload(exc, "dailymed")
            return {
                "source": "dailymed",
                "source_url": _dailymed_url(q),
                "count": len(dm_page["items"]),
                "total": dm_page["total"],
                "items": dm_page["items"],
                "fallback_from": "openfda",
            }

        return {
            "source": "openfda",
            "source_url": f"https://open.fda.gov/apis/{endpoint}/",
            "count": len(page["items"]),
            "total": page["total"],
            "items": page["items"],
        }

    @guarded_tool(mcp, name="clinical_trials", source="clinicaltrials")
    async def clinical_trials(
        query: str,
        status: str | None = None,
        limit: int = 10,
        cursor: str | None = None,
    ) -> dict:
        """Search ClinicalTrials.gov v2 studies (keyless).

        `query` is a free-text term (condition, drug, title...). `status`
        filters by overall status, e.g. "RECRUITING" or "COMPLETED". Returns
        compact study records (NCT id, title, status, type, phases,
        conditions, interventions, enrollment, start date, sponsor) plus
        `total` and `next_cursor`; pass the cursor for the next page. Empty
        lists are true upstream answers.

        Args:
            query: Free-text search term.
            status: Optional overall status filter.
            limit: Studies per page, 1-100 (default 10).
            cursor: nextPageToken from a previous call.
        """
        if not query.strip():
            return tool_error("query must not be empty", source="clinicaltrials")
        if not 1 <= limit <= 100:
            return tool_error(f"limit must be 1-100, got {limit}", source="clinicaltrials")
        try:
            page = await clinicaltrials.search(
                query.strip(),
                status=status.strip() if status else None,
                limit=limit,
                cursor=cursor,
            )
        except ProviderError as exc:
            return provider_error_payload(exc, "clinicaltrials")
        return {
            "source": "clinicaltrials",
            "source_url": f"https://clinicaltrials.gov/search?term={quote(query)}",
            "total": page["total"],
            "count": len(page["items"]),
            "items": page["items"],
            "next_cursor": page["next_cursor"],
        }

    return {"drug": drug, "clinical_trials": clinical_trials}
