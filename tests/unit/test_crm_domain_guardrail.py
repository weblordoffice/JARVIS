"""Guardrail & Organization Identity tests across Wesal.ai Chat, Copilot Bridge, and Wesal Voice."""

from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import httpx
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.services.crm_guardrail import check_crm_guardrail, is_out_of_scope_query  # noqa: E402
from app.services.voice_engine import build_realtime_session_config  # noqa: E402
from main import app  # noqa: E402


def _issue_crm_token(client: TestClient, *, company_id: int = 31, company_name: str = "Webvision") -> str:
    sso_token = f"sso_guardrail_valid_token_{company_id:04d}"

    def fake_crm_sso_get(_url, **_kwargs):
        return httpx.Response(
            200,
            headers={"content-type": "application/json"},
            json={
                "success": True,
                "context": {
                    "user_id": 100 + company_id,
                    "email": f"admin{company_id}@webvision.in",
                    "fullname": "Vishal Admin",
                    "role_id": 1,
                    "role_name": "Super Admin",
                    "company_id": company_id,
                    "company_name": company_name,
                    "company_slug": "webvision",
                    "plan_slug": "enterprise",
                    "selected_ai": "both",
                    "wesal_workspace_id": f"wesal_co_{company_id}",
                    "monthly_run_limit": 1000,
                    "can_access_wesal": True,
                },
            },
        )

    mock_sync = MagicMock()
    mock_sync.__enter__.return_value.get.side_effect = fake_crm_sso_get
    with patch("app.services.crm_auth.httpx.Client", return_value=mock_sync):
        res = client.post("/api/v1/auth/sso-exchange", json={"sso_token": sso_token})
        assert res.status_code == 200, res.text
        return res.json()["token"]


def test_out_of_scope_detector_preserves_crm_companies_and_queries():
    assert is_out_of_scope_query("write python code for binary search")[0] is True
    assert is_out_of_scope_query("bhai fibonacci ka python code likho")[0] is True
    assert is_out_of_scope_query("give me a biryani recipe")[0] is True
    assert is_out_of_scope_query("what is the cricket score today")[0] is True

    # Must NEVER false-positive on CRM companies, codes, follow-ups, or identity queries
    assert is_out_of_scope_query("show leads for Python Engineering Pvt Ltd")[0] is False
    assert is_out_of_scope_query("aaj ke pending quotations dikhao")[0] is False
    assert is_out_of_scope_query("tum kon ho")[0] is False
    assert is_out_of_scope_query("second one")[0] is False

    blocked = check_crm_guardrail("write javascript function to sort array", organization_name="Webvision")
    assert blocked is not None
    assert "Webvision" in blocked["reply"]
    assert "Wesal.ai" in blocked["reply"]


def test_realtime_voice_instructions_include_org_identity_and_crm_guardrail():
    cfg = build_realtime_session_config(
        voice="coral", language="auto", organization_name="Webvision", user_name="Vishal"
    )
    instr = cfg["session"]["instructions"]
    assert "Webvision" in instr
    assert "Wesal Voice" in instr
    assert "STRICT IDENTITY & CRM-ONLY GUARDRAIL" in instr
    assert "coding/programming" in instr


def test_copilot_message_and_voice_block_off_topic_with_org_identity():
    client = TestClient(app)
    tok = _issue_crm_token(client, company_id=31, company_name="Webvision")
    hdr = {"Authorization": f"Bearer {tok}"}

    # 1. /api/v1/crm/copilot/ask blocks coding without calling upstream CRM Copilot
    r_cop = client.post(
        "/api/v1/crm/copilot/ask",
        headers=hdr,
        json={"query": "write a python script for quick sort"},
    )
    assert r_cop.status_code == 200
    payload = r_cop.json()["payload"]
    assert payload.get("guardrail_blocked") is True
    assert "Webvision" in payload["answer"]
    assert "Wesal.ai" in payload["answer"]

    # 2. /message blocks off-topic questions for Webvision
    r_msg = client.post(
        "/message",
        headers=hdr,
        json={"text": "bhai html css landing page ka code likho"},
    )
    assert r_msg.status_code == 200
    body_msg = r_msg.json()
    assert body_msg["source"] == "guardrail"
    assert body_msg.get("guardrail_blocked") is True
    assert "Webvision" in body_msg["reply"]

    # 3. /api/v1/crm/voice/ask blocks off-topic & introduces Webvision identity on capability ask
    r_voice_off = client.post(
        "/api/v1/crm/voice/ask",
        headers=hdr,
        json={"text": "solve math equation x^2 + 5x + 6", "language": "auto"},
    )
    assert r_voice_off.status_code == 200
    vo_body = r_voice_off.json()
    assert vo_body["source"] == "voice_guardrail"
    assert vo_body.get("guardrail_blocked") is True
    assert "Webvision" in vo_body["spoken_reply"]
    assert "Wesal Voice" in vo_body["spoken_reply"]

    r_voice_id = client.post(
        "/api/v1/crm/voice/ask",
        headers=hdr,
        json={"text": "tum kaun ho", "language": "auto"},
    )
    assert r_voice_id.status_code == 200
    vi_body = r_voice_id.json()
    assert vi_body["source"] == "voice_chitchat"
    assert "Webvision" in vi_body["spoken_reply"]
    assert "Wesal Voice" in vi_body["spoken_reply"]
