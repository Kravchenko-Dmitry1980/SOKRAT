import json
from pathlib import Path

from openapi_spec_validator import validate

ROOT = Path(__file__).resolve().parents[3]
SPEC_PATH = ROOT / "contracts" / "openapi.yaml"

EXPECTED_OPERATIONS = {
    ("get", "/health"),
    ("get", "/auth/csrf"),
    ("post", "/auth/login"),
    ("post", "/auth/logout"),
    ("get", "/me"),
    ("post", "/auth/accept-invite"),
    ("post", "/auth/reset-password"),
    ("get", "/books/{slug}"),
    ("get", "/editions/{id}/manifest"),
    ("get", "/editions/{id}/file"),
    ("head", "/editions/{id}/file"),
    ("get", "/editions/{id}/download"),
    ("get", "/courses/{id}/search"),
    ("get", "/fragments/{id}"),
    ("post", "/access/redeem"),
    ("get", "/me/learning"),
    ("put", "/me/progress/{resource_id}"),
    ("get", "/me/notes"),
    ("post", "/me/notes"),
    ("patch", "/me/notes/{id}"),
    ("delete", "/me/notes/{id}"),
    ("post", "/conversations"),
    ("get", "/conversations"),
    ("get", "/conversations/{id}/messages"),
    ("post", "/conversations/{id}/messages"),
    ("get", "/jobs/{id}"),
    ("get", "/courses/{id}/lessons"),
    ("get", "/lessons/{id}"),
    ("get", "/media/{id}/file"),
    ("head", "/media/{id}/file"),
    ("get", "/media/{id}/transcript"),
    ("get", "/media/{id}/captions"),
    ("get", "/exercises/{id}"),
    ("post", "/exercises/{id}/attempts"),
    ("get", "/exercises/{id}/attempts/latest"),
    ("get", "/attempts/{id}"),
    ("post", "/teacher-questions"),
    ("get", "/teacher-questions"),
    ("post", "/teacher-questions/{id}/replies"),
    ("get", "/author/materials"),
    ("get", "/author/editions"),
    ("get", "/author/publications/{id}"),
    ("post", "/author/assets"),
    ("post", "/author/imports"),
    ("post", "/author/courses"),
    ("patch", "/author/courses/{id}"),
    ("post", "/author/lessons"),
    ("patch", "/author/lessons/{id}"),
    ("post", "/author/exercises"),
    ("patch", "/author/exercises/{id}"),
    ("post", "/author/publications/{id}/approve"),
    ("post", "/author/publications/{id}/publish"),
    ("post", "/author/publications/{id}/archive"),
    ("get", "/author/attempts"),
    ("post", "/author/attempts/{id}/reviews"),
    ("post", "/admin/invitations"),
    ("post", "/admin/reset-tokens"),
    ("post", "/admin/entitlements"),
    ("post", "/admin/entitlements/{id}/revoke"),
    ("post", "/admin/activation-codes"),
    ("get", "/admin/usage"),
    ("get", "/admin/audit"),
    ("get", "/admin/resources"),
    ("get", "/admin/offers"),
    ("post", "/admin/offers"),
    ("patch", "/admin/offers/{id}"),
}


def load_spec() -> dict:
    return json.loads(SPEC_PATH.read_text(encoding="utf-8"))


def test_openapi_is_valid_31_and_covers_the_entire_http_map() -> None:
    spec = load_spec()
    validate(spec)
    operations = {
        (method, path)
        for path, path_item in spec["paths"].items()
        for method in path_item
        if method in {"get", "post", "put", "patch", "delete", "head"}
    }

    assert spec["openapi"].startswith("3.1.")
    assert operations == EXPECTED_OPERATIONS


def test_mutations_require_csrf_and_path_parameters_are_complete() -> None:
    spec = load_spec()
    for path, path_item in spec["paths"].items():
        declared = {
            parameter["name"]
            for parameter in path_item.get("parameters", [])
            if parameter["in"] == "path"
        }
        declared.update(
            parameter["name"]
            for operation in path_item.values()
            if isinstance(operation, dict)
            for parameter in operation.get("parameters", [])
            if parameter["in"] == "path"
        )
        assert set(part[1:-1] for part in path.split("/") if part.startswith("{")) <= declared

        for method in {"post", "put", "patch", "delete"} & path_item.keys():
            parameters = path_item[method].get("parameters", [])
            headers = {parameter["name"] for parameter in parameters if parameter["in"] == "header"}
            assert "X-CSRF-Token" in headers, (method, path)


def test_public_exercise_contract_never_exposes_rubric_or_answer() -> None:
    spec = load_spec()
    properties = spec["components"]["schemas"]["ExercisePublic"]["properties"]
    forbidden = {"answer", "correct_answer", "correct_option", "rubric", "expected_answer"}

    assert forbidden.isdisjoint(properties)


def test_latest_attempt_contract_is_nullable_and_requires_course_access() -> None:
    spec = load_spec()
    operation = spec["paths"]["/exercises/{id}/attempts/latest"]["get"]
    schema = operation["responses"]["200"]["content"]["application/json"]["schema"]

    assert operation["x-required-capability"] == "lesson.read"
    assert schema["oneOf"] == [
        {"$ref": "#/components/schemas/AttemptView"},
        {"type": "null"},
    ]


def test_anonymous_endpoints_do_not_inherit_session_security() -> None:
    spec = load_spec()
    assert spec["paths"]["/health"]["get"]["security"] == []
    assert spec["paths"]["/auth/csrf"]["get"]["security"] == []
    assert spec["paths"]["/books/{slug}"]["get"]["security"] == []


def test_sensitive_identity_responses_are_documented_as_private_no_store() -> None:
    spec = load_spec()
    expected_header = {"$ref": "#/components/headers/CacheControlPrivateNoStore"}
    operations = {
        ("get", "/auth/csrf"),
        ("post", "/auth/login"),
        ("post", "/auth/logout"),
        ("get", "/me"),
        ("post", "/auth/accept-invite"),
        ("post", "/auth/reset-password"),
        ("post", "/admin/invitations"),
        ("post", "/admin/reset-tokens"),
    }

    assert spec["components"]["headers"]["CacheControlPrivateNoStore"]["example"] == (
        "private, no-store"
    )
    assert spec["components"]["headers"]["CacheControlPrivateNoStore"]["required"] is True
    assert spec["components"]["responses"]["Error"]["headers"]["Cache-Control"] == (expected_header)
    for method, path in operations:
        for response in spec["paths"][path][method]["responses"].values():
            resolved_response = response
            if "$ref" in response:
                component_name = response["$ref"].rsplit("/", 1)[1]
                resolved_response = spec["components"]["responses"][component_name]
            assert resolved_response["headers"]["Cache-Control"] == expected_header, (
                f"Missing private no-store contract on {method.upper()} {path}"
            )


def test_identity_password_and_login_limits_match_the_contract() -> None:
    schemas = load_spec()["components"]["schemas"]
    expected = {
        "LoginInput": {"login": (3, 120), "password": (8, 128)},
        "AcceptInviteInput": {"login": (3, 120), "password": (8, 128)},
        "ResetPasswordInput": {"new_password": (8, 128)},
    }

    for schema_name, fields in expected.items():
        properties = schemas[schema_name]["properties"]
        for field_name, (minimum, maximum) in fields.items():
            assert properties[field_name]["minLength"] == minimum
            assert properties[field_name]["maxLength"] == maximum


def test_user_view_exposes_nullable_active_organization() -> None:
    user_view = load_spec()["components"]["schemas"]["UserView"]
    active_org = user_view["properties"]["active_org_id"]

    assert active_org["type"] == ["string", "null"]
    assert active_org["format"] == "uuid"
    assert "active_org_id" in user_view["required"]


def test_author_import_contract_uses_header_idempotency_and_explicit_target() -> None:
    spec = load_spec()
    operation = spec["paths"]["/author/imports"]["post"]
    headers = {parameter["name"] for parameter in operation["parameters"]}
    schema_ref = operation["requestBody"]["content"]["application/json"]["schema"]["$ref"]
    schema_name = schema_ref.rsplit("/", 1)[1]
    properties = spec["components"]["schemas"][schema_name]["properties"]

    assert "Idempotency-Key" in headers
    assert {"asset_id", "resource_kind", "resource_id"} <= properties.keys()
    assert "idempotency_key" not in properties


def test_admin_offer_creation_contract_is_idempotent_and_has_no_price_or_active_default() -> None:
    spec = load_spec()
    operation = spec["paths"]["/admin/offers"]["post"]
    headers = {parameter["name"] for parameter in operation["parameters"]}
    assert {"X-CSRF-Token", "Idempotency-Key"} <= headers
    assert (
        operation["responses"]["201"]["content"]["application/json"]["schema"]["$ref"]
        == "#/components/schemas/OfferView"
    )

    create_schema = spec["components"]["schemas"]["OfferCreateInput"]
    create_properties = create_schema["properties"]
    assert set(create_schema["required"]) == {
        "title",
        "resource_type",
        "resource_id",
        "capabilities",
        "terms_text",
    }
    assert {"is_active", "price_kop", "price"}.isdisjoint(create_properties)

    offer_properties = spec["components"]["schemas"]["OfferView"]["properties"]
    assert set(offer_properties) == {
        "id",
        "title",
        "version",
        "resource_type",
        "resource_id",
        "edition_id",
        "capabilities",
        "access_duration_days",
        "terms_text",
        "is_active",
    }
