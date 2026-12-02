"""A personal agent's HTTPS client for an owner-chosen aSecret server."""

from __future__ import annotations

import os
import re
from collections.abc import Callable
from urllib.parse import quote

from ._authorization import Grant, Pairing, register, renew
from ._wire import (
    ProtocolError,
    Transport,
    ASecretServerError,
    discovery,
    public_directory,
    require,
    resource,
    string,
)
from .types import (
    AddressResponse,
    OrderStatusResponse,
    Disconnected,
    Discovery,
    PublicDirectory,
    RequestResponse,
    SaveResponse,
    SetupResponse,
    WebsiteFormLink,
)

__all__ = ["Agent", "Grant", "Pairing", "ProtocolError", "ASecretServer", "ASecretServerError"]


class ASecretServer:
    def __init__(self, origin: str, *, casecret: str | os.PathLike | None = None, timeout: float = 15):
        self._transport = Transport(origin, casecret, timeout)

    def discover(self) -> Discovery:
        return discovery(self._transport)

    def directory(self) -> PublicDirectory:
        info = self.discover()
        require("directory_url" in info, "This server does not publish a directory")
        return public_directory(self._transport.request(info["directory_url"]), info["operations"])

    def owner_setup_link(self) -> str:
        info = self.discover()
        require("owner_setup_url" in info, "The server does not offer a public setup link")
        return info["owner_setup_url"]

    def private_save_link(self, detail_type: str) -> str:
        info = self.discover()
        types = list(info.get("save_detail_types", []))
        if "payment-method-setup" in info["profiles"]:
            types.append("payment_method")
        require(
            "private-save-link" in info["profiles"] and detail_type in types,
            "The server does not offer a private save link for this type",
        )
        return self._transport.origin + "/save/" + detail_type

    def website_form_link(self) -> WebsiteFormLink:
        info = self.discover()
        require("private_form_url" in info, "The server does not offer a private website form")
        return {
            "private_form_url": info["private_form_url"],
            "document_upload": "document-upload-form" in info["profiles"],
            **({"id_number": True} if "id-number-form" in info["profiles"] else {}),
            **({"membership_number": True} if "membership-form" in info["profiles"] else {}),
        }

    def register_client(self, name: str, redirect_uri: str, *, persistent: bool = True) -> str:
        """Register a public client once when the selected server offers registration."""
        return register(self._transport, name, redirect_uri, persistent)

    def begin_connection(self, client_id: str, redirect_uri: str, *, persistent: bool = True) -> Pairing:
        return Pairing(self._transport, client_id, redirect_uri, persistent)

    def pair_local(self, *, present: Callable[[str], object], name: str | None = None, client_id: str | None = None,
                   redirect_uri: str | None = None, persistent: bool = False, timeout: float = 180) -> Grant:
        """Present one consent URL and receive the return on this computer. Nothing is saved to disk."""
        from ._loopback import pair_local
        return pair_local(self, present=present, name=name, client_id=client_id, redirect_uri=redirect_uri,
                          persistent=persistent, timeout=timeout)

    def renew(self, grant: Grant) -> Grant:
        """Serialize renewal per connection and replace the stored grant with the returned grant."""
        return renew(self._transport, grant)

    def connect(self, grant: Grant | None = None, *, access_token: str | None = None) -> Agent:
        if grant is not None:
            require(
                isinstance(grant, Grant)
                and grant.origin == self._transport.origin
                and access_token is None,
                "Use a grant for the selected server",
            )
            access_token = grant.access_token
        require(
            string(access_token) and re.fullmatch(r"[!-~]+", access_token),
            "A host access token is required",
        )
        return Agent(self._transport, self.discover(), access_token)


def resource_id(value):
    require(string(value) and value not in {".", ".."}, "Invalid resource identifier")
    return quote(value, safe="")


class Agent:
    """A connected host session. Private values are never inputs to these methods."""

    def __init__(self, transport, info, token):
        self._transport = transport
        self._info = info
        self._token = token

    def _request(self, method, path, *, data=None, key=None):
        headers = {"Authorization": "Bearer " + self._token, "ASecret-Version": "0.2"}
        if key is not None:
            headers["Idempotency-Key"] = key
        return self._transport.request(
            self._info["api_base"].rstrip("/") + path, method=method, headers=headers, data=data
        )

    def _create(self, data, key, profile, receipt, order=None):
        require(
            string(key) and 1 <= len(key) <= 200 and key.strip() == key and re.fullmatch(r"[ -~]+", key),
            "Choose a stable idempotency key of 1–200 printable ASCII characters",
        )
        require(
            profile in self._info["profiles"] and data["operation"] in self._info["operations"],
            "The server does not support this operation",
        )
        result = self._request("POST", "/requests", data=data, key=key)
        return resource(self._transport, result, operation=receipt, order_id=order)

    def request_setup(self, *, idempotency_key: str) -> SetupResponse:
        return self._create({"operation": "details.request_setup"}, idempotency_key, "setup-invitation", "setup")

    def request_save(self, detail_type: str, *, idempotency_key: str) -> SaveResponse:
        if detail_type == "payment_method":
            return self._create(
                {"operation": "payments.save_method"}, idempotency_key, "payment-method-setup", "save"
            )
        require(detail_type in self._info.get("save_detail_types", []), "Unsupported private detail type")
        return self._create(
            {"operation": "details.save", "detail_type": detail_type},
            idempotency_key,
            "save-detail",
            "save",
        )

    def request_order_status(self, recipient: str, order_id: str, *, idempotency_key: str) -> OrderStatusResponse:
        require(string(recipient) and len(recipient) <= 200, "Choose a merchant")
        require(string(order_id) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}", order_id), "Invalid order identifier")
        return self._create({"operation": "orders.get_status", "recipient": recipient, "order_id": order_id},
                            idempotency_key, "order-status", "status", order_id)

    def request_address(
        self, recipient: str, order_id: str, *, idempotency_key: str, reference: str | None = None
    ) -> AddressResponse:
        require(string(recipient) and string(order_id), "Specify the recipient and order")
        data = {
            "operation": "orders.set_delivery_address",
            "recipient": recipient,
            "order_id": order_id,
            "requested_fields": ["postal_address"],
        }
        if reference is not None:
            require(
                "detail-reference" in self._info["profiles"]
                and string(reference)
                and re.fullmatch(r"ref://detail/[0-9a-f]{32}", reference),
                "Invalid or unsupported reference",
            )
            data["reference"] = reference
        return self._create(data, idempotency_key, "delivery-address", "address", order_id)

    def status(self, request_id: str) -> RequestResponse:
        value = self._request("GET", "/requests/" + resource_id(request_id))
        return resource(self._transport, value, expected_id=request_id)

    def cancel(self, request_id: str) -> RequestResponse:
        value = self._request("POST", "/requests/" + resource_id(request_id) + "/cancel")
        return resource(self._transport, value, expected_id=request_id)

    def disconnect(self, connection_id: str) -> Disconnected:
        value = self._request("POST", "/connections/" + resource_id(connection_id) + "/disconnect")
        require(value == {"state": "disconnected"}, "Invalid disconnect response")
        return value
