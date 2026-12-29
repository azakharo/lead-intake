import uuid

from fastapi.testclient import TestClient

MISSING_UUID = "00000000-0000-4000-8000-000000000000"


def _create(client: TestClient, payload: dict[str, object]) -> dict[str, object]:
    response = client.post("/api/v1/leads", json=payload)
    assert response.status_code == 201, response.text
    return response.json()


def test_swagger_docs_available_without_auth(client: TestClient) -> None:
    assert client.get("/docs").status_code == 200
    assert client.get("/redoc").status_code == 200


def test_openapi_schema_documents_auth_and_endpoints(client: TestClient) -> None:
    response = client.get("/openapi.json")
    assert response.status_code == 200, response.text
    schema = response.json()

    assert schema["info"]["title"] == "Lead Intake API"
    scheme = schema["components"]["securitySchemes"]["ApiKeyAuth"]
    assert scheme == {
        "type": "apiKey",
        "in": "header",
        "name": "X-API-Key",
        "description": "Статический ключ из `BACKEND_API_KEY`.",
    }

    assert set(schema["paths"]) == {
        "/health",
        "/api/v1/leads",
        "/api/v1/leads/{lead_id}",
        "/api/v1/leads/{lead_id}/decision",
    }
    assert "security" not in schema["paths"]["/health"]["get"]
    assert schema["paths"]["/api/v1/leads"]["post"]["security"] == [{"ApiKeyAuth": []}]
    assert schema["paths"]["/api/v1/leads/{lead_id}"]["get"]["security"] == [
        {"ApiKeyAuth": []}
    ]
    assert "security" not in schema["paths"]["/api/v1/leads/{lead_id}"][
        "patch"
    ] or schema["paths"]["/api/v1/leads/{lead_id}"]["patch"]["security"] == [
        {"ApiKeyAuth": []}
    ]
    assert schema["paths"]["/api/v1/leads/{lead_id}/decision"]["post"]["security"] == [
        {"ApiKeyAuth": []}
    ]


def test_health_without_auth(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_auth_required_missing_key(client: TestClient) -> None:
    response = client.get(f"/api/v1/leads/{MISSING_UUID}")
    assert response.status_code == 401


def test_auth_required_wrong_key(client: TestClient) -> None:
    response = client.get(
        f"/api/v1/leads/{MISSING_UUID}",
        headers={"X-API-Key": "wrong-key"},
    )
    assert response.status_code == 401


def test_create_lead_normalizes_and_derives_domain(
    auth_client: TestClient, lead_payload: dict[str, object]
) -> None:
    response = auth_client.post("/api/v1/leads", json=lead_payload)
    assert response.status_code == 201, response.text
    body = response.json()
    assert uuid.UUID(body["id"])
    assert body["email"] == "ivan@acme.io"
    assert body["company_domain"] == "acme.io"
    assert body["contact_name"] == "Ivan Petrov"
    assert body["company_name"] == "Acme LLC"
    assert body["raw_request"] == "Need CRM automation"
    assert body["status"] == "new"
    assert body["duplicate"] is False
    assert body["telegram_user_id"] == 123456789


def test_create_lead_rejected_auto(
    auth_client: TestClient, lead_payload: dict[str, object]
) -> None:
    lead_payload["status"] = "rejected_auto"
    body = _create(auth_client, lead_payload)
    assert body["status"] == "rejected_auto"


def test_create_lead_invalid_input(
    auth_client: TestClient, lead_payload: dict[str, object]
) -> None:
    bad_email = {**lead_payload, "email": "not-an-email"}
    assert auth_client.post("/api/v1/leads", json=bad_email).status_code == 422

    missing_field = {k: v for k, v in lead_payload.items() if k != "raw_request"}
    assert auth_client.post("/api/v1/leads", json=missing_field).status_code == 422


def test_duplicate_by_email(
    auth_client: TestClient, lead_payload: dict[str, object]
) -> None:
    first = _create(auth_client, lead_payload)
    second_response = auth_client.post(
        "/api/v1/leads",
        json={**lead_payload, "email": "IVAN@acme.io", "company_domain": "other.io"},
    )
    assert second_response.status_code == 200, second_response.text
    second = second_response.json()
    assert second["duplicate"] is True
    assert second["id"] == first["id"]


def test_duplicate_by_domain(
    auth_client: TestClient, lead_payload: dict[str, object]
) -> None:
    first = _create(auth_client, lead_payload)
    second_response = auth_client.post(
        "/api/v1/leads",
        json={**lead_payload, "email": "olga@acme.io", "company_domain": "acme.io"},
    )
    assert second_response.status_code == 200, second_response.text
    second = second_response.json()
    assert second["duplicate"] is True
    assert second["id"] == first["id"]


def test_get_lead(auth_client: TestClient, lead_payload: dict[str, object]) -> None:
    created = _create(auth_client, lead_payload)
    response = auth_client.get(f"/api/v1/leads/{created['id']}")
    assert response.status_code == 200
    assert response.json()["id"] == created["id"]


def test_get_lead_not_found(auth_client: TestClient) -> None:
    response = auth_client.get(f"/api/v1/leads/{MISSING_UUID}")
    assert response.status_code == 404


def test_patch_lead(auth_client: TestClient, lead_payload: dict[str, object]) -> None:
    created = _create(auth_client, lead_payload)
    update = {
        "enrichment_data": {"title": "Acme CRM", "description": "Automation"},
        "ai_score": 85,
        "ai_summary": "Needs CRM automation",
        "ai_rationale": "Logistics, 400 docs/month",
        "draft_proposal": "Hello Ivan...",
        "manager_message_id": 555,
    }
    response = auth_client.patch(f"/api/v1/leads/{created['id']}", json=update)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "pending_approval"
    assert body["enrichment_data"] == update["enrichment_data"]
    assert body["ai_score"] == 85
    assert body["ai_summary"] == update["ai_summary"]
    assert body["ai_rationale"] == update["ai_rationale"]
    assert body["draft_proposal"] == update["draft_proposal"]
    assert body["manager_message_id"] == 555


def test_patch_lead_invalid_score(
    auth_client: TestClient, lead_payload: dict[str, object]
) -> None:
    created = _create(auth_client, lead_payload)
    response = auth_client.patch(
        f"/api/v1/leads/{created['id']}", json={"ai_score": 101}
    )
    assert response.status_code == 422


def test_patch_lead_not_found(auth_client: TestClient) -> None:
    response = auth_client.patch(f"/api/v1/leads/{MISSING_UUID}", json={"ai_score": 50})
    assert response.status_code == 404


def test_patch_rejected_auto_conflict(
    auth_client: TestClient, lead_payload: dict[str, object]
) -> None:
    created = _create(auth_client, {**lead_payload, "status": "rejected_auto"})
    response = auth_client.patch(
        f"/api/v1/leads/{created['id']}", json={"ai_score": 50}
    )
    assert response.status_code == 409


def test_decision_approve(
    auth_client: TestClient, lead_payload: dict[str, object]
) -> None:
    created = _create(auth_client, lead_payload)
    auth_client.patch(f"/api/v1/leads/{created['id']}", json={"ai_score": 80})
    response = auth_client.post(
        f"/api/v1/leads/{created['id']}/decision", json={"action": "approve"}
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "approved"
    assert body["onboarding_api_key"]


def test_decision_reject(
    auth_client: TestClient, lead_payload: dict[str, object]
) -> None:
    created = _create(auth_client, lead_payload)
    auth_client.patch(f"/api/v1/leads/{created['id']}", json={"ai_score": 20})
    response = auth_client.post(
        f"/api/v1/leads/{created['id']}/decision", json={"action": "reject"}
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "rejected"
    assert body["onboarding_api_key"] is None


def test_decision_conflict_terminal_status(
    auth_client: TestClient, lead_payload: dict[str, object]
) -> None:
    created = _create(auth_client, lead_payload)
    auth_client.patch(f"/api/v1/leads/{created['id']}", json={"ai_score": 80})
    first = auth_client.post(
        f"/api/v1/leads/{created['id']}/decision", json={"action": "approve"}
    )
    assert first.status_code == 200

    second = auth_client.post(
        f"/api/v1/leads/{created['id']}/decision", json={"action": "reject"}
    )
    assert second.status_code == 409

    after = auth_client.get(f"/api/v1/leads/{created['id']}").json()
    assert after["status"] == "approved"


def test_decision_invalid_action(
    auth_client: TestClient, lead_payload: dict[str, object]
) -> None:
    created = _create(auth_client, lead_payload)
    response = auth_client.post(
        f"/api/v1/leads/{created['id']}/decision", json={"action": "maybe"}
    )
    assert response.status_code == 422


def test_decision_lead_not_found(auth_client: TestClient) -> None:
    response = auth_client.post(
        f"/api/v1/leads/{MISSING_UUID}/decision", json={"action": "approve"}
    )
    assert response.status_code == 404
