# Changelog

One changelog for both packages here: `@asecret/sdk` (js) and `asecret-sdk` (python). They share version numbers.

## 0.1.0 (not yet published)

First release of `@asecret/sdk` and `asecret-sdk`. They continue the person side of `@afile/sdk` and `afile-sdk` 0.2.0: on 2 December 2026 aFile split in two, and aFile now keeps files while aSecret keeps secrets and private details.

- They speak the aSecret Protocol 0.2: discovery at `/.well-known/asecret`, and requests send `asecret-version: 0.2`.
- JavaScript: `discover`, `connectServer`, `getPublicDirectory`, `privateSaveLink`, `privateWebsiteFormLink`, `privateOwnerSetupLink`, `assistantInstructions` and `ServerError` from `@asecret/sdk`; pairing through OAuth with PKCE from `@asecret/sdk/authorization`; and `@asecret/sdk/crypto`, which seals and opens an agent's own secrets on its machine.
- Python: `ASecretServer` and `ASecretServerError`, imported from `asecret_sdk`, with pairing on this computer (`pair_local`), asks, status and cancel. It has no crypto module yet.
- An agent linked to its person on asecret.sh asks through api.asecret.sh with its own token as the access token: saving a detail (`details.save`) and setting several up (`details.request_setup`). Everything else needs a person's own aSecret server.
- MIT License, held by "aSecret, part of aGroup".

Not here: files, notes, share links and receive links. They stay in `@afile/sdk` and `afile-sdk`.
