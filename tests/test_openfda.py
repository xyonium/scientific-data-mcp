from __future__ import annotations

import httpx
import pytest
import respx
from mcp.server.fastmcp import FastMCP

from scientific_data_mcp.config import Settings
from scientific_data_mcp.errors import AuthError, NotFound, UpstreamDrift
from scientific_data_mcp.http import PoliteClient
from scientific_data_mcp.providers.openfda import OpenFdaProvider
from scientific_data_mcp.runtime import build_service
from scientific_data_mcp.tools.clinical import register

BASE = "https://api.fda.gov"


@pytest.fixture
async def provider():
    settings = Settings(host_delays={"api.fda.gov": 0.0})
    async with PoliteClient(settings) as client:
        yield OpenFdaProvider(client, settings)


@pytest.fixture
async def tools():
    settings = Settings(
        host_delays={
            "api.fda.gov": 0.0,
            "dailymed.nlm.nih.gov": 0.0,
            "clinicaltrials.gov": 0.0,
        }
    )
    service = build_service(settings)
    registered = register(FastMCP("test"), service)
    yield registered
    await service.aclose()


@respx.mock
async def test_search_returns_results_and_total(provider):
    respx.get(f"{BASE}/drug/label.json").mock(
        return_value=httpx.Response(
            200,
            json={"results": [{"id": "x"}], "meta": {"results": {"total": 39}}},
        )
    )
    page = await provider.search("drug/label", 'openfda.brand_name:"advil"', 1, 0)
    assert page["total"] == 39
    assert page["items"][0]["id"] == "x"


@respx.mock
async def test_no_matches_404_is_empty(provider):
    respx.get(f"{BASE}/drug/label.json").mock(
        return_value=httpx.Response(
            404, json={"error": {"code": "NOT_FOUND", "message": "No matches found!"}}
        )
    )
    page = await provider.search("drug/label", "nope", 1, 0)
    assert page == {"items": [], "total": 0}


@respx.mock
async def test_404_without_not_found_is_not_found(provider):
    respx.get(f"{BASE}/drug/label.json").mock(
        return_value=httpx.Response(404, json={"error": {"code": "OTHER"}})
    )
    with pytest.raises(NotFound):
        await provider.search("drug/label", "x", 1, 0)


@respx.mock
async def test_401_is_auth(provider):
    respx.get(f"{BASE}/drug/label.json").mock(return_value=httpx.Response(401))
    with pytest.raises(AuthError):
        await provider.search("drug/label", "x", 1, 0)


@respx.mock
async def test_missing_results_is_drift(provider):
    respx.get(f"{BASE}/drug/label.json").mock(
        return_value=httpx.Response(200, json={"meta": {}})
    )
    with pytest.raises(UpstreamDrift):
        await provider.search("drug/label", "x", 1, 0)


@respx.mock
async def test_tool_empty_and_validation(tools):
    respx.get(f"{BASE}/drug/label.json").mock(
        return_value=httpx.Response(
            404, json={"error": {"code": "NOT_FOUND", "message": "No matches found!"}}
        )
    )
    result = await tools["drug"]('openfda.brand_name:"zzzz"')
    assert result["source"] == "openfda"
    assert result["count"] == 0
    assert result["items"] == []
    assert "aspect" in (await tools["drug"]("x", aspect="nope"))["error"]
    assert "source" in (await tools["drug"]("x", source="nope"))["error"]
    assert "query" in (await tools["drug"](" "))["error"]
    assert "limit" in (await tools["drug"]("x", limit=0))["error"]
    assert "limit" in (await tools["drug"]("x", limit=11))["error"]
    assert "skip" in (await tools["drug"]("x", skip=-1))["error"]


@respx.mock
async def test_drug_label_or_query_and_aspects(tools):
    label_route = respx.get(url__regex=rf"{BASE}/drug/label\.json\?.*").mock(
        return_value=httpx.Response(200, json={"results": [{"id": "l1"}], "meta": {"results": {"total": 1}}})
    )
    event_route = respx.get(url__regex=rf"{BASE}/drug/event\.json\?.*").mock(
        return_value=httpx.Response(200, json={"results": [{"id": "e1"}], "meta": {"results": {"total": 1}}})
    )
    enforce_route = respx.get(url__regex=rf"{BASE}/drug/enforcement\.json\?.*").mock(
        return_value=httpx.Response(200, json={"results": [{"id": "r1"}], "meta": {"results": {"total": 1}}})
    )
    res_label = await tools["drug"]("advil")
    assert res_label["source"] == "openfda" and res_label["count"] == 1
    assert "fallback_from" not in res_label
    raw_label_url = str(label_route.calls.last.request.url)
    assert 'openfda.brand_name:%22advil%22+OR+openfda.generic_name:%22advil%22+OR+openfda.substance_name:%22advil%22' in raw_label_url

    res_event = await tools["drug"]('patient.drug.medicinalproduct:"ibuprofen"', aspect="adverse_event")
    assert res_event["source"] == "openfda" and event_route.called
    assert "patient.drug.medicinalproduct" in str(event_route.calls.last.request.url)

    res_enforce = await tools["drug"]('reason_for_recall:"contamination"', aspect="enforcement")
    assert res_enforce["source"] == "openfda" and enforce_route.called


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
    assert "fallback_from" not in (await tools["drug"]("advil", source="openfda"))
    assert "DailyMed" in (await tools["drug"]("x", aspect="adverse_event", source="dailymed"))["hint"]
    assert "DailyMed" in (await tools["drug"]("a:b", source="dailymed"))["hint"]
    assert "DailyMed" in (await tools["drug"]("advil", source="dailymed", skip=1))["hint"]


@respx.mock
async def test_drug_fallback_both_empty_preserves_fallback_from(tools):
    respx.get(url__regex=rf"{BASE}/drug/label\.json\?.*").mock(
        return_value=httpx.Response(404, json={"error": {"code": "NOT_FOUND"}})
    )
    respx.get("https://dailymed.nlm.nih.gov/dailymed/services/v2/spls.json").mock(
        return_value=httpx.Response(200, json={"data": [], "metadata": {"total_elements": 0}})
    )
    miss = await tools["drug"]("zzzzunknown")
    assert miss["source"] == "dailymed"
    assert miss["fallback_from"] == "openfda"
    assert miss["count"] == 0
    assert miss["total"] == 0
    assert miss["items"] == []


@respx.mock
async def test_drug_no_fallback_on_openfda_drift(tools):
    respx.get(url__regex=rf"{BASE}/drug/label\.json\?.*").mock(return_value=httpx.Response(200, json={"meta": {}}))
    res = await tools["drug"]("advil")
    assert res["source"] == "openfda" and res["suspect_drift"] is True


@respx.mock
async def test_api_key_is_sent_when_configured():
    settings = Settings(openfda_api_key="key123", host_delays={"api.fda.gov": 0.0})
    async with PoliteClient(settings) as client:
        provider = OpenFdaProvider(client, settings)
        route = respx.get(f"{BASE}/drug/label.json").mock(
            return_value=httpx.Response(200, json={"results": [], "meta": {"results": {"total": 0}}})
        )
        await provider.search("drug/label", "x", 1, 0)
        assert route.calls.last.request.url.params["api_key"] == "key123"


@respx.mock
async def test_search_preserves_literal_plus_or(provider):
    route = respx.get(url__regex=rf"{BASE}/drug/label\.json\?.*").mock(
        return_value=httpx.Response(200, json={"results": [{"id": "1"}], "meta": {"results": {"total": 39}}})
    )
    page = await provider.search("drug/label", 'openfda.brand_name:"advil"+OR+openfda.generic_name:"advil"', 3, 0)
    raw_url = str(route.calls.last.request.url)
    assert "+OR+" in raw_url and "%2B" not in raw_url and page["total"] == 39


@respx.mock
async def test_drug_escapes_quotes_and_backslashes_in_plain_query(tools):
    def _respond(request: httpx.Request) -> httpx.Response:
        if "%22%22advil" in str(request.url):
            return httpx.Response(400, json={"error": {"code": "BAD_REQUEST"}})
        return httpx.Response(
            200, json={"results": [{"id": "l1"}], "meta": {"results": {"total": 1}}}
        )

    route = respx.get(url__regex=rf"{BASE}/drug/label\.json\?.*").mock(side_effect=_respond)
    res = await tools["drug"]('"advil\\1"', source="openfda")
    assert "error" not in res
    assert "suspect_drift" not in res
    assert res["source"] == "openfda"
    raw_url = str(route.calls.last.request.url)
    assert "openfda.brand_name:%22%5C%22advil%5C%5C1%5C%22%22" in raw_url
