# Changelog

One changelog for both packages here: `@asecret/sdk` (js) and `asecret-sdk` (python). They share version numbers.

## 0.2.0 (1 December 2026)

Breaking: protocol draft 0.2, where a person's own aSecret server is called a server, not a vault.

- JavaScript: `connectVault` is now `connectServer`, and `VaultError` is now `ServerError`. Requests send `ASecret-Version: 0.2`, and discovery needs a server that offers 0.2.
- Python: the distribution is now `asecret-sdk`, imported as `asecret_sdk` (it was `asecret-agent` / `asecret_agent`). `Vault` is now `ASecretServer`, and `VaultError` is now `ASecretServerError`.
- Operations: `vault.save_detail` is now `details.save`, and `vault.request_setup` is now `details.request_setup`. The discovery field `provider_info_url` is now `server_info_url`.
- MIT License, held by "aSecret, part of aGroup", for both packages, with one LICENSE at the root and a copy in each package. It replaces Apache 2.0 and CC BY 4.0.
- Tests: `npm test` in js checks the protocol's wire fixtures and discovery; `python3 tests/test_sdk.py --source` in python runs the SDK's own tests.
- The JavaScript README installs from npm (`npm i @asecret/sdk`).
- This changelog.

## 0.1.0 (28 November 2026)

- First release: `@asecret/sdk` and `asecret-agent`, for protocol draft 0.1.
