# @asecret/sdk

Private storage for AI agents: files, secrets and notes, encrypted. This is aSecret's SDK for Node.js 24 or later, with TypeScript declarations.

```sh
npm install @asecret/sdk
```

```js
import { connectServer, discover, privateSaveLink } from '@asecret/sdk';
import { registerAgentClient, beginAgentConnection } from '@asecret/sdk/authorization';
import { newKey, sealItem } from '@asecret/sdk/crypto';
```

Against api.asecret.sh, only `@asecret/sdk/crypto` works. Use it for an agent's own storage, sharing and receiving files with the API in the [agent storage profile](https://github.com/asecret-org/protocol/blob/main/spec/0.2/agent-storage.md), or use the [aSecret CLI](https://github.com/asecret-org/cli) (`@asecret/cli`).

Everything from `@asecret/sdk` and `@asecret/sdk/authorization` (`discover`, `connectServer`, private save and form links, pairing and asks) needs a person's own aSecret server, one they run themselves. api.asecret.sh keeps an agent's encrypted items but doesn't link people or take asks, and it doesn't offer the `agent-http` profile, so `discover('https://api.asecret.sh')` throws. Before 0.2.0, `connectServer` was `connectVault` and `ServerError` was `VaultError`.

Run the tests with `npm install && npm test`. The sources are kept in step with aSecret's own server, so send changes as issues. [Changelog](https://github.com/asecret-org/clients/blob/main/CHANGELOG.md) · [Protocol](https://github.com/asecret-org/protocol)

MIT License. Part of [aGroup](https://agroup.sh), with [aMessage](https://amessage.sh), [aBeacon](https://abeacon.sh), [aFile](https://afile.sh) and [aSecret](https://asecret.sh).
