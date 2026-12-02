"""The HTTPS boundary for aSecret agent-http 0.2. Only specified results reach callers."""

import http.client
import json
import re
import ssl
from datetime import datetime
from typing import TypeGuard
from urllib.parse import urlencode, urlsplit


class ProtocolError(ValueError):
    """The server or input does not meet the negotiated protocol."""


class ASecretServerError(Exception):
    """A server error with a bounded, public code."""

    def __init__(self, status, code):
        self.status = status
        self.code = code
        super().__init__(f"aSecret returned HTTP {status} ({code})")


ERRORS = {
    "invalid_request",
    "unsupported_operation",
    "unsupported_version",
    "access_paused",
    "invalid_token",
    "insufficient_scope",
    "not_found",
    "idempotency_conflict",
    "rate_limited",
    "unsupported_recipient",
}
DETAILS = {
    "postal_address",
    "email",
    "phone",
    "membership",
    "secure_note",
    "api_key",
    "password",
    "id_number",
    "document",
}
STATES = {
    "awaiting_owner",
    "authorized",
    "dispatch_committed",
    "outcome_unknown",
    "declined",
    "canceled",
    "expired",
    "failed",
}


def require(condition, message):
    if not condition:
        raise ProtocolError(message)


def string(value: object) -> TypeGuard[str]:
    return isinstance(value, str) and bool(value)


def url_parts(value, *, loopback=False):
    require(
        string(value) and value.isascii() and not re.search(r"[\x00-\x20\x7f\\#]", value),
        "Expected a valid absolute URL",
    )
    try:
        parsed = urlsplit(value)
        port = parsed.port
        valid_host = parsed.hostname and re.fullmatch(
            r"(?:[a-zA-Z0-9_.-]+|\[[0-9a-fA-F:.]+\])(?::[0-9]+)?", parsed.netloc
        )
    except ValueError:
        raise ProtocolError("Invalid URL authority") from None
    local = loopback and parsed.scheme == "http" and parsed.hostname in {"127.0.0.1", "::1"}
    require(
        (parsed.scheme == "https" or local) and valid_host and port != 0,
        "Expected an HTTPS address or registered loopback callback",
    )
    return parsed


def authority(parsed):
    return parsed.scheme, parsed.hostname, parsed.port or (443 if parsed.scheme == "https" else 80)


def provider_origin(value):
    parts = url_parts(value)
    require(parts.path in {"", "/"} and "?" not in value, "Choose only the HTTPS server origin")
    host = "[" + parts.hostname + "]" if ":" in parts.hostname else parts.hostname
    return "https://" + host + (f":{parts.port}" if parts.port not in (None, 443) else "")


def distinct_object(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "Duplicate member in server response")
        result[key] = value
    return result


class Transport:
    def __init__(self, origin, casecret, timeout):
        self.origin = provider_origin(origin)
        self._address = url_parts(self.origin)
        self._context = ssl.create_default_context()
        if casecret is not None:
            self._context.load_verify_locations(casecret=casecret)
        require(isinstance(timeout, (int, float)) and 0 < timeout < float("inf"), "Invalid HTTPS timeout")
        self._timeout = timeout

    def endpoint(self, value, *, query=True):
        p = url_parts(value)
        require(
            authority(p) == authority(self._address) and (query or "?" not in value),
            "Unexpected server endpoint",
        )
        return value

    def request(self, url, *, method="GET", headers=None, data=None, form=None):
        endpoint = urlsplit(self.endpoint(url))
        path = endpoint.path or "/"
        if endpoint.query:
            path += "?" + endpoint.query
        headers = {"Accept": "application/json", **(headers or {})}
        body = None
        if data is not None:
            headers["Content-Type"] = "application/json"
            body = json.dumps(data, separators=(",", ":"), allow_nan=False).encode("utf-8")
        elif form is not None:
            headers["Content-Type"] = "application/x-www-form-urlencoded"
            body = urlencode(form).encode("ascii")
        conn = http.client.HTTPSConnection(
            self._address.hostname,
            self._address.port or 443,
            context=self._context,
            timeout=self._timeout,
        )
        try:
            conn.request(method, path, body=body, headers=headers)
            response = conn.getresponse()
            require(not 300 <= response.status < 400, "The server returned a redirect")
            require(response.headers.get_content_type() == "application/json", "Expected a JSON response")
            raw = response.read(65537)
            require(len(raw) <= 65536, "Oversized server response")
            try:
                result = json.loads(
                    raw.decode("utf-8"),
                    object_pairs_hook=distinct_object,
                    parse_constant=lambda _: invalid_number(),
                )
            except (UnicodeError, json.JSONDecodeError, RecursionError):
                raise ProtocolError("Invalid JSON response") from None
            require(isinstance(result, dict), "Expected a JSON object")
            if not 200 <= response.status < 300:
                code = result.get("error")
                # Servers may add problem details (status, code, detail, next) beside "error".
                known = (
                    set(result) <= {"error", "status", "code", "detail", "next"}
                    and isinstance(code, str)
                    and code in ERRORS
                    and result.get("code", code) == code
                )
                raise ASecretServerError(response.status, code if known else "provider_error")
            return result
        finally:
            conn.close()


def invalid_number():
    raise ProtocolError("Invalid JSON number")


def string_list(value):
    return (
        isinstance(value, list)
        and bool(value)
        and all(string(x) for x in value)
        and len(set(value)) == len(value)
    )


def discovery(transport):
    doc = transport.request(transport.origin + "/.well-known/asecret")
    for key in ("versions", "operations", "profiles"):
        require(string_list(doc.get(key)), "Invalid server capabilities")
    profiles = doc["profiles"]
    ops = doc["operations"]
    require("0.2" in doc["versions"] and "agent-http" in profiles, "Unsupported server binding")
    require("order-status" not in profiles or "orders.get_status" in ops, "Invalid order status capabilities")
    result = {key: doc[key] for key in ("versions", "operations", "profiles")}
    result["api_base"] = transport.endpoint(doc.get("api_base"), query=False)
    for key in ("owner_setup_url", "private_form_url", "server_info_url", "directory_url"):
        if key in doc:
            result[key] = transport.endpoint(doc[key], query=False)
    require(("mcp_endpoint" in doc) == ("mcp-http" in profiles), "Invalid MCP discovery")
    if "mcp_endpoint" in doc:
        result["mcp_endpoint"] = transport.endpoint(doc["mcp_endpoint"])
    save_types = "save-detail" in profiles or "private-save-link" in profiles
    require(("save_detail_types" in doc) == save_types, "Invalid save capabilities")
    if save_types:
        types = doc["save_detail_types"]
        require(string_list(types) and set(types) <= DETAILS, "Invalid private save types")
        result["save_detail_types"] = types
    require("setup-invitation" not in profiles or "details.request_setup" in ops, "Missing setup operation")
    require("save-detail" not in profiles or "details.save" in ops, "Missing save operation")
    require(
        "payment-method-setup" not in profiles or "payments.save_method" in ops,
        "Missing payment setup operation",
    )
    require(
        not {"document-upload-form", "membership-form", "id-number-form"}.intersection(profiles) or "private_form_url" in result,
        "Missing private form link",
    )
    return result


def public_directory(doc, advertised):
    require(set(doc) == {"version", "operations", "integrations"} and doc["version"] == "0.2",
            "Invalid public directory")
    ops = doc["operations"]
    require((ops == [] or string_list(ops)) and set(ops) <= set(advertised),
            "Invalid directory operations")
    require(isinstance(doc["integrations"], list), "Invalid integration list")
    seen = set()
    for entry in doc["integrations"]:
        fields = {"kind", "id", "name", "operations"}
        require(isinstance(entry, dict) and fields <= set(entry) <= fields | {"regions"}
                and entry["kind"] in ("assistant", "merchant"), "Invalid integration")
        for key in ("name", "id"):
            value = entry[key]
            require(isinstance(value, str) and 1 <= len(value) <= 200
                    and not re.search(r"[\x00-\x1f\x7f-\x9f\u061c\u200e\u200f\u2028-\u202e\u2066-\u2069]", value),
                    "Invalid public integration name or ID")
        require(string_list(entry["operations"]) and set(entry["operations"]) <= set(ops),
                "Unlisted integration operation")
        if "regions" in entry:
            regions = entry["regions"]
            require(string_list(regions) and all(re.fullmatch(r"[A-Z]{2}", r) for r in regions),
                    "Invalid public integration regions")
        identity = (entry["kind"], entry["id"])
        require(identity not in seen, "Duplicate integration")
        seen.add(identity)
    return doc


def resource(transport, value, *, expected_id=None, operation=None, order_id=None):
    rid, state = value.get("request_id"), value.get("state")
    require(
        string(rid) and (expected_id is None or rid == expected_id) and string(state),
        "Invalid request identifier or state",
    )
    if "review_url" in value:
        require(
            set(value) == {"request_id", "state", "expires_at", "review_url"}
            and state == "awaiting_owner",
            "Invalid owner invitation",
        )
        transport.endpoint(value["review_url"])
        date = value["expires_at"]
        require(
            string(date)
            and re.fullmatch(r"\d{4}-\d\d-\d\d[Tt]\d\d:\d\d:\d\d(?:\.\d+)?(?:Z|\+00:00)", date),
            "Invalid invitation expiration",
        )
        try:
            datetime.fromisoformat(date.replace("Z", "+00:00"))
        except ValueError:
            raise ProtocolError("Invalid invitation expiration") from None
    elif state == "confirmed":
        require(
            set(value) == {"request_id", "state", "receipt_id", "result"}
            and string(value["receipt_id"])
            and isinstance(value["result"], dict),
            "Invalid receipt",
        )
        result = value["result"]
        saved = result == {"detail_status": "saved"} and operation in (None, "save")
        addressed = (
            operation in (None, "address")
            and set(result) == {"order_id", "delivery_address_status"}
            and result["delivery_address_status"] == "accepted"
            and string(result["order_id"])
            and (order_id is None or order_id == result["order_id"])
        )
        known_status = (
            operation in (None, "status") and set(result) == {"order_id", "order_status"}
            and string(result["order_id"]) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}", result["order_id"])
            and (order_id is None or order_id == result["order_id"])
            and result["order_status"] in ("pending", "processing", "shipped", "delivered", "canceled", "unknown")
        )
        ready = result == {"owner_status": "ready"} and operation in (None, "setup")
        require(saved or addressed or known_status or ready, "Unexpected receipt contents")
    else:
        require(set(value) == {"request_id", "state"} and state in STATES, "Invalid request state")
    return value
