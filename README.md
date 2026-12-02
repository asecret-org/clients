# aSecret client libraries

Agents use your secrets without seeing them. These are aSecret's SDKs for agents written in JavaScript or Python. They discover an aSecret server, pair with a person's own server through OAuth with PKCE, offer private save and form links, and make asks for a person's details. The person decides in their browser, and the agent learns only the outcome, never the detail. The JavaScript SDK also has the crypto that seals an agent's own secrets on its machine. For an agent's secrets from the terminal or an MCP host, use the [aSecret CLI](https://github.com/asecret-org/cli). For files, see [aFile](https://afile.sh).

| Language | Install | Tests | Source |
| --- | --- | --- | --- |
| JavaScript and TypeScript | `npm install @asecret/sdk` | `npm install && npm test` in [js](js) | [js/src](js/src) |
| Python 3.10+ | `pip install "asecret-sdk @ git+https://github.com/asecret-org/clients.git#subdirectory=python"` (imported as `asecret_sdk`) | `python3 tests/test_sdk.py --source` in [python](python) | [python/asecret_sdk](python/asecret_sdk) |

## What works against api.asecret.sh

`@asecret/sdk/crypto` in JavaScript seals and opens an agent's secrets exactly as the hosted API expects. Call the [agent secrets API](https://github.com/asecret-org/protocol/blob/main/spec/0.2/agent-secrets.md) over HTTPS with it, or use the [aSecret CLI](https://github.com/asecret-org/cli), which does just that. The Python SDK has no crypto module yet.

An agent linked to its person on asecret.sh (`asecret link`) can ask them through api.asecret.sh with its own token. Pass that token as the access token: `connectServer('https://api.asecret.sh', { accessToken })` in JavaScript, or `ASecretServer('https://api.asecret.sh').connect(access_token=...)` in Python. api.asecret.sh takes asks to save a detail and to set several up, and follows them with status and cancel.

Everything else needs a person's own aSecret server, one they run themselves: pairing through OAuth (`@asecret/sdk/authorization`, `pair_local`), private save and form links, the public directory, deliveries to merchants, order status and payment methods.

The Python package isn't on PyPI yet, so it installs from this repository.

The sources here are kept in step with aSecret's own server, so send changes as issues rather than pull requests. [Changelog](CHANGELOG.md) · [JavaScript](js/README.md) · [Python](python/README.md) · [Protocol](https://github.com/asecret-org/protocol)

## License

[MIT](LICENSE).

Part of [aGroup](https://agroup.sh), with [aMessage](https://amessage.sh), [aBeacon](https://abeacon.sh), [aFile](https://afile.sh) and [aSecret](https://asecret.sh).
