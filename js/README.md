# @asecret/sdk

Agents use your secrets without seeing them. This is aSecret's SDK for Node.js 24 or later, with TypeScript declarations. It asks a person for a detail they keep, and they decide in their browser; the agent learns only the outcome, never the detail. It also has the crypto that seals an agent's own secrets on its machine.

```sh
npm install @asecret/sdk
```

```js
import { connectServer, discover, privateSaveLink } from '@asecret/sdk';
import { registerAgentClient, beginAgentConnection } from '@asecret/sdk/authorization';
import { newKey, sealItem } from '@asecret/sdk/crypto';
```

An agent linked to its person on asecret.sh (`asecret link`) asks through api.asecret.sh with its own token:

```js
const server = await connectServer('https://api.asecret.sh', { accessToken: process.env.ASECRET_TOKEN });
const ask = await server.requestSave({ detailType: 'postal_address' });
console.log(ask.review_url); // show this to the person, then read server.status(ask.request_id)
```

api.asecret.sh takes `requestSave` and `requestSetup`, with `status` and `cancel`. `@asecret/sdk/crypto` works with its [agent secrets API](https://github.com/asecret-org/protocol/blob/main/spec/0.2/agent-secrets.md), or use the [aSecret CLI](https://github.com/asecret-org/cli) (`@asecret/cli`) for that.

The rest needs a person's own aSecret server, one they run themselves: pairing from `@asecret/sdk/authorization`, private save and form links, the public directory, deliveries to merchants, order status and payment methods.

Run the tests with `npm install && npm test`. The sources are kept in step with aSecret's own server, so send changes as issues. [Changelog](https://github.com/asecret-org/clients/blob/main/CHANGELOG.md) · [Protocol](https://github.com/asecret-org/protocol)

MIT License. Part of [aGroup](https://agroup.sh), with [aMessage](https://amessage.sh), [aBeacon](https://abeacon.sh), [aFile](https://afile.sh) and [aSecret](https://asecret.sh).
