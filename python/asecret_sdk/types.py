"""Public data returned to an agent that implements aSecret draft 0.2."""

from typing import Literal, TypedDict


class _Capabilities(TypedDict):
    versions: list[str]
    profiles: list[str]
    operations: list[str]
    api_base: str


class Discovery(_Capabilities, total=False):
    owner_setup_url: str
    server_info_url: str
    directory_url: str
    private_form_url: str
    mcp_endpoint: str
    save_detail_types: list[str]


class _DirectoryRegion(TypedDict, total=False):
    regions: list[str]


class PublicIntegration(_DirectoryRegion):
    kind: Literal["assistant", "merchant"]
    id: str
    name: str
    operations: list[str]


class PublicDirectory(TypedDict):
    version: Literal["0.2"]
    operations: list[str]
    integrations: list[PublicIntegration]


class _FormCapabilities(TypedDict, total=False):
    membership_number: Literal[True]
    id_number: Literal[True]


class WebsiteFormLink(_FormCapabilities):
    private_form_url: str
    document_upload: bool


class Invitation(TypedDict):
    request_id: str
    state: Literal["awaiting_owner"]
    review_url: str
    expires_at: str


class RequestState(TypedDict):
    request_id: str
    state: Literal[
        "awaiting_owner",
        "authorized",
        "dispatch_committed",
        "outcome_unknown",
        "declined",
        "canceled",
        "expired",
        "failed",
    ]


class _Confirmation(TypedDict):
    request_id: str
    state: Literal["confirmed"]
    receipt_id: str


class SetupResult(TypedDict):
    owner_status: Literal["ready"]


class SetupReady(_Confirmation):
    result: SetupResult


class SaveResult(TypedDict):
    detail_status: Literal["saved"]


class AddressResult(TypedDict):
    order_id: str
    delivery_address_status: Literal["accepted"]


class Saved(_Confirmation):
    result: SaveResult


class AddressAccepted(_Confirmation):
    result: AddressResult


class Disconnected(TypedDict):
    state: Literal["disconnected"]


SetupResponse = Invitation | RequestState | SetupReady
SaveResponse = Invitation | RequestState | Saved
AddressResponse = Invitation | RequestState | AddressAccepted
class OrderStatusResult(TypedDict):
    order_id: str
    order_status: Literal["pending", "processing", "shipped", "delivered", "canceled", "unknown"]


class SharedOrderStatus(_Confirmation):
    result: OrderStatusResult


OrderStatusResponse = Invitation | RequestState | SharedOrderStatus
RequestResponse = Invitation | RequestState | SetupReady | Saved | AddressAccepted | SharedOrderStatus
