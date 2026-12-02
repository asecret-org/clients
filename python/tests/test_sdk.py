"""Check the Python SDK against the wire fixtures and boundaries of its public methods."""

import json
import http.client
import socket
import sys
import unittest
from email.message import Message
from io import BytesIO
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlencode, urlsplit

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
# In aSecret the SDK is in python/ and the wire files in spec/0.2/. In asecret-org/clients this file is
# python/tests/test_sdk.py, beside copies of fixtures.json and messages.schema.json.
SPEC = ROOT / "spec/0.2" if (ROOT / "spec/0.2").is_dir() else HERE
if "--source" in sys.argv:
    sys.argv.remove("--source")
    sys.path.insert(0, str(ROOT / "python" if (ROOT / "python/asecret_sdk").is_dir() else ROOT))
from asecret_sdk import ProtocolError, ASecretServer, ASecretServerError
from asecret_sdk._authorization import grant_from
from asecret_sdk._wire import DETAILS, STATES, public_directory, resource


class WireTests(unittest.TestCase):
    def setUp(self):
        self.origin = "https://server.example"
        self.server = ASecretServer(self.origin)
        self.transport = self.server._transport

    def test_pairing_accepts_only_the_matching_owner_return(self):
        metadata = {"issuer": self.origin, "authorization_endpoint": self.origin + "/authorize",
                    "token_endpoint": self.origin + "/token", "code_challenge_methods_supported": ["S256"]}
        result = {"access_token": "private-token", "token_type": "bearer", "expires_in": 60, "connection_id": "id"}

        def present(url):
            params = parse_qs(urlsplit(url).query)
            callback = urlsplit(params["redirect_uri"][0])
            self.assertEqual(params["scope"], ["asecret.request"])
            self.assertEqual(params["code_challenge_method"], ["S256"])
            state = params["state"][0]
            for query, host, path, expected in [
                ({"code": "secret", "state": "other"}, callback.netloc, callback.path, 400),
                ({"code": "secret", "state": [state, state]}, callback.netloc, callback.path, 400),
                ({"code": "secret", "state": state, "iss": "https://other.example"}, callback.netloc, callback.path, 400),
                ({"code": "secret", "error": "access_denied", "state": state}, callback.netloc, callback.path, 400),
                ({"code": "secret", "state": state}, "other.example", callback.path, 404),
                ({"code": "secret", "state": state}, callback.netloc, "/wrong", 404),
                ({"code": "secret", "state": state, "iss": self.origin}, callback.netloc, callback.path, 200),
                ({"code": "secret", "state": state}, callback.netloc, callback.path, 409),
            ]:
                connection = http.client.HTTPConnection(callback.hostname, callback.port, timeout=2)
                try:
                    connection.request("GET", path + "?" + urlencode(query, doseq=True), headers={"Host": host})
                    response = connection.getresponse()
                    self.assertEqual(response.status, expected)
                    self.assertEqual(response.getheader("Cache-Control"), "no-store")
                    self.assertNotIn(b"secret", response.read())
                finally:
                    connection.close()

        with (patch.object(self.server, "register_client", return_value="test-client") as registered,
              patch.object(self.transport, "request", side_effect=[metadata, result]) as network):
            grant = self.server.pair_local(name="Travel agent", present=present)
            registered.assert_called_once()
            self.assertEqual(registered.call_args.args[1], network.call_args.kwargs["form"]["redirect_uri"])
            self.assertEqual(grant.access_token, result["access_token"])
            self.assertNotIn(grant.access_token, repr(grant))

    def test_loopback_unavailable_timeout_and_decline(self):
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            listener.listen()
            callback = f"http://127.0.0.1:{listener.getsockname()[1]}/return"
            with self.assertRaisesRegex(ProtocolError, "unavailable"):
                self.server.pair_local(present=lambda url: None, client_id="test", redirect_uri=callback)
        metadata = {"issuer": self.origin, "authorization_endpoint": self.origin + "/authorize",
                    "token_endpoint": self.origin + "/token", "code_challenge_methods_supported": ["S256"]}
        with patch.object(self.transport, "request", return_value=metadata) as network:
            with self.assertRaisesRegex(ProtocolError, "timed out"):
                self.server.pair_local(present=lambda url: None, client_id="test", redirect_uri=callback, timeout=0.01)
            flow = self.server.begin_connection("test", callback)
            state = parse_qs(urlsplit(flow.authorization_url).query)["state"][0]
            with self.assertRaisesRegex(ProtocolError, "owner declined"):
                flow.finish(callback + "?" + urlencode({"state": state, "error": "access_denied"}))
            with self.assertRaisesRegex(ProtocolError, "expired"):
                flow.finish(callback + "?" + urlencode({"state": state, "code": "late"}))
            self.assertEqual(network.call_count, 2)

    def test_invalid_grant_is_rejected_before_use(self):
        good = {"token_type": "bearer", "expires_in": 60, "connection_id": "id", "access_token": "token"}
        for change in [{"access_token": "token\r\n"}, {"access_token": "é"}, {"connection_id": ".."}, {"connection_id": "."}]:
            with self.subTest(change=change), self.assertRaisesRegex(ProtocolError, "Invalid host grant"):
                grant_from({**good, **change}, self.origin, "client")

    def test_protocol_fixtures(self):
        fixtures = json.loads((SPEC / "fixtures.json").read_text())
        for fixture in fixtures:
            shape, value = fixture["shape"], fixture["message"]
            if shape not in {"discovery", "publicDirectory", "stateOnly", "addressConfirmed", "orderStatusConfirmed", "saveConfirmed", "setupConfirmed", "created"}:
                continue
            with (
                self.subTest(shape=shape, value=value),
                patch.object(self.transport, "request", return_value=value),
            ):

                def verify(shape=shape, value=value):
                    if shape == "publicDirectory":
                        return public_directory(value, ["orders.get_status"])
                    return (
                        self.server.discover() if shape == "discovery" else resource(self.transport, value)
                    )

                if fixture["valid"]:
                    self.assertEqual(verify(), value)
                else:
                    with self.assertRaises(ProtocolError):
                        verify()
        shapes = json.loads((SPEC / "messages.schema.json").read_text())["definitions"]
        self.assertEqual(DETAILS, set(shapes["saveRequest"]["properties"]["detail_type"]["enum"]))
        self.assertEqual(STATES, set(shapes["stateOnly"]["properties"]["state"]["enum"]))

    def test_same_origin_before_credentials(self):
        self.transport.request = Mock(
            return_value={
                "versions": ["0.2"],
                "operations": ["details.save"],
                "profiles": ["agent-http"],
                "api_base": "https://other.example/v1",
            }
        )
        with self.assertRaises(ProtocolError):
            self.server.connect(access_token="fixture-token")
        self.transport.request.assert_called_once_with(self.origin + "/.well-known/asecret")
        for url in (
            "https://@server.example/form",
            "https://server.example/form#",
            "https://[::1]other.example/",
            "http://server.example/",
        ):
            with self.subTest(url=url), self.assertRaises(ProtocolError):
                self.transport.endpoint(url)

    def test_results_are_bound_and_filtered(self):
        valid = {
            "state": "confirmed",
            "request_id": "r",
            "receipt_id": "receipt",
            "result": {"order_id": "1", "delivery_address_status": "accepted"},
        }
        for value, kwargs in [
            (valid, {"operation": "save"}),
            (valid, {"operation": "status"}),
            ({**valid, "result": {"order_id": "1", "order_status": "shipped"}}, {"operation": "address"}),
            ({**valid, "result": {"order_id": "1", "order_status": "processing"}}, {"order_id": "2"}),
            (valid, {"order_id": "2"}),
            (valid, {"expected_id": "different"}),
            ({**valid, "extra": "private value"}, {}),
            ({**valid, "result": {"detail_status": "saved", "value": "x"}}, {}),
            (
                {
                    "request_id": "r",
                    "state": "awaiting_owner",
                    "review_url": "https://elsewhere.example/",
                    "expires_at": "2026-01-01T00:00:00Z",
                },
                {},
            ),
        ]:
            with self.subTest(kwargs=kwargs), self.assertRaises(ProtocolError):
                resource(self.transport, value, **kwargs)

    def test_transport_refuses_redirects_and_untrusted_content(self):
        for status, content, body, error in [
            (307, "text/plain", b"redirect", ProtocolError),
            (200, "text/html", b"private provider HTML", ProtocolError),
            (200, "application/json", b'{"test":1,"test":2}', ProtocolError),
            (200, "application/json", b" " * 65537, ProtocolError),
            (400, "application/json", b'{"error":"a private message"}', ASecretServerError),
            (401, "application/json", b'{"error":"invalid_token"}', ASecretServerError),
        ]:
            headers = Message()
            headers["Content-Type"] = content
            headers["Location"] = "https://elsewhere.example/"
            response = Mock(status=status, headers=headers, read=BytesIO(body).read)
            with (
                self.subTest(status=status, content=content),
                patch("asecret_sdk._wire.http.client.HTTPSConnection") as connect,
            ):
                connect.return_value.getresponse.return_value = response
                with self.assertRaises(error) as caught:
                    self.transport.request(
                        self.origin + "/v1", headers={"Authorization": "Bearer fixture-token"}
                    )
                connect.assert_called_once()
                self.assertNotIn("private", str(caught.exception))
                if error is ASecretServerError:
                    self.assertEqual(
                        caught.exception.code, "invalid_token" if status == 401 else "provider_error"
                    )

    def test_unsupported_operation_stays_local(self):
        info = {
            "versions": ["0.2"],
            "operations": ["orders.set_delivery_address"],
            "profiles": ["agent-http", "delivery-address"],
            "api_base": self.origin + "/v1",
        }
        with patch.object(self.transport, "request", return_value=info) as network:
            agent = self.server.connect(access_token="host-token")
            with self.assertRaises(ProtocolError):
                agent.request_save("document", idempotency_key="task")
            with self.assertRaises(ProtocolError):
                agent.request_address(
                    "shop", "1", idempotency_key="task", reference="ref://detail/" + "a" * 32
                )
            network.assert_called_once()


if __name__ == "__main__":
    unittest.main()
