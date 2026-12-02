"""Owner-approved, public-client OAuth with PKCE. Credentials stay on the agent host."""

import base64
import hashlib
import hmac
import re
import secrets
import threading
import time
from dataclasses import dataclass, field
from urllib.parse import parse_qs, parse_qsl, urlencode, urlsplit, urlunsplit

from ._wire import authority, require, string, url_parts


@dataclass(frozen=True)
class Grant:
    origin: str
    client_id: str
    connection_id: str
    expires_at: float
    access_token: str = field(repr=False)
    refresh_token: str | None = field(default=None, repr=False)


def grant_from(value, origin, client_id):
    ttl = value.get("expires_in")
    require(
        isinstance(value.get("token_type"), str)
        and value["token_type"].lower() == "bearer"
        and string(value.get("access_token"))
        and re.fullmatch(r"[!-~]+", value["access_token"])
        and string(value.get("connection_id"))
        and value["connection_id"] not in (".", "..")
        and type(ttl) is int
        and 0 < ttl < 2**43,
        "Invalid host grant",
    )
    refresh = value.get("refresh_token")
    require("refresh_token" not in value or string(refresh), "Invalid renewal credential")
    return Grant(
        origin, client_id, value["connection_id"], time.time() + ttl, value["access_token"], refresh
    )


def metadata(transport):
    data = transport.request(transport.origin + "/.well-known/oauth-authorization-server")
    require(data.get("issuer") == transport.origin, "Unexpected OAuth issuer")
    return data


def register(transport, name, redirect_uri, persistent):
    callback = url_parts(redirect_uri, loopback=True)
    require(
        "?" not in redirect_uri and (callback.scheme != "http" or callback.port is not None),
        "Register an HTTPS or loopback callback without query parameters",
    )
    require(
        string(name) and len(name) <= 80 and name.strip() == name and name.isprintable(),
        "Choose a public agent name of 1–80 characters",
    )
    info = metadata(transport)
    require("registration_endpoint" in info, "This server requires a registered client ID and callback")
    endpoint = transport.endpoint(info["registration_endpoint"])
    grants, scopes = info.get("grant_types_supported"), info.get("scopes_supported")
    ongoing = (
        persistent
        and isinstance(grants, list)
        and "refresh_token" in grants
        and isinstance(scopes, list)
        and "offline_access" in scopes
    )
    params = {
        "client_name": name,
        "redirect_uris": [redirect_uri],
        "token_endpoint_auth_method": "none",
        "grant_types": ["authorization_code", "refresh_token"] if ongoing else ["authorization_code"],
        "response_types": ["code"],
        "scope": "asecret.request offline_access" if ongoing else "asecret.request",
    }
    answer = transport.request(endpoint, method="POST", data=params)
    require(
        string(answer.get("client_id"))
        and answer.get("redirect_uris") == [redirect_uri]
        and answer.get("token_endpoint_auth_method") == "none"
        and "client_secret" not in answer,
        "Unexpected public-client registration",
    )
    return answer["client_id"]


class Pairing:
    """Keep this object on the host. Pass only authorization_url to the owner's browser."""

    def __init__(self, transport, client_id, redirect_uri, persistent):
        require(string(client_id), "Register an agent client ID")
        expected = url_parts(redirect_uri, loopback=True)
        require("?" not in redirect_uri, "Register a callback without a query")
        info = metadata(transport)
        methods = info.get("code_challenge_methods_supported")
        require(isinstance(methods, list) and "S256" in methods, "The server must support S256 PKCE")
        authorization = transport.endpoint(info.get("authorization_endpoint"))
        self._endpoint = transport.endpoint(info.get("token_endpoint"))
        self._transport = transport
        self._client_id = client_id
        self._redirect_uri = redirect_uri
        self._expected = expected
        self._verifier = secrets.token_urlsafe(48)
        self._state = secrets.token_urlsafe(32)
        self._lock = threading.Lock()
        self._expires = time.monotonic() + 300
        challenge = base64.urlsafe_b64encode(hashlib.sha256(self._verifier.encode("ascii")).digest())
        params = {
            "client_id": client_id,
            "response_type": "code",
            "scope": "asecret.request",
            "redirect_uri": redirect_uri,
            "state": self._state,
            "code_challenge_method": "S256",
            "code_challenge": challenge.rstrip(b"=").decode("ascii"),
        }
        grants, scopes = info.get("grant_types_supported"), info.get("scopes_supported")
        if (
            persistent
            and isinstance(grants, list)
            and "refresh_token" in grants
            and isinstance(scopes, list)
            and "offline_access" in scopes
        ):
            params["scope"] = "asecret.request offline_access"
        parts = urlsplit(authorization)
        fixed = [
            (k, v)
            for k, v in parse_qsl(parts.query, keep_blank_values=True)
            if k not in {*params, "scope", "resource"}
        ]
        self.authorization_url = urlunsplit(parts._replace(query=urlencode(fixed + list(params.items()))))

    def _return_parameters(self, callback_url: str):
        received = url_parts(callback_url, loopback=True)
        query = parse_qs(received.query, keep_blank_values=True, max_num_fields=64)
        states = query.get("state", [])
        codes, errors = query.get("code", []), query.get("error", [])
        require(
            authority(received) == authority(self._expected)
            and (received.path or "/") == (self._expected.path or "/")
            and len(states) == 1 and states[0].isascii() and hmac.compare_digest(states[0], self._state)
            and query.get("iss", [self._transport.origin]) == [self._transport.origin]
            and ((len(codes) == 1 and bool(codes[0]) and not errors)
                 or (len(errors) == 1 and bool(errors[0]) and not codes)),
            "Invalid owner return",
        )
        return query

    def finish(self, callback_url: str) -> Grant:
        query = self._return_parameters(callback_url)
        with self._lock:
            require(self._verifier is not None and time.monotonic() < self._expires, "Invalid or expired owner return")
            verifier, self._verifier = self._verifier, None
        if "error" in query:
            require(query["error"] != ["access_denied"], "The owner declined the connection")
            raise ValueError("The server could not authorize the connection")
        codes = query["code"]
        value = self._transport.request(
            self._endpoint,
            method="POST",
            form={
                "grant_type": "authorization_code",
                "client_id": self._client_id,
                "redirect_uri": self._redirect_uri,
                "code": codes[0],
                "code_verifier": verifier,
            },
        )
        return grant_from(value, self._transport.origin, self._client_id)


def renew(transport, grant):
    require(
        isinstance(grant, Grant) and grant.origin == transport.origin and string(grant.refresh_token),
        "Pair this agent with the selected server for ongoing access",
    )
    info = metadata(transport)
    grants = info.get("grant_types_supported")
    require(
        isinstance(grants, list) and "refresh_token" in grants, "The server cannot renew this connection"
    )
    value = transport.request(
        transport.endpoint(info.get("token_endpoint")),
        method="POST",
        form={
            "grant_type": "refresh_token",
            "client_id": grant.client_id,
            "refresh_token": grant.refresh_token,
        },
    )
    next_grant = grant_from(value, transport.origin, grant.client_id)
    require(
        next_grant.connection_id == grant.connection_id
        and string(next_grant.refresh_token)
        and next_grant.refresh_token != grant.refresh_token,
        "Invalid renewed credential",
    )
    return next_grant
