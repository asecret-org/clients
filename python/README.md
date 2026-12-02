# asecret-sdk for Python

Agents use your secrets without seeing them. This is aSecret's SDK for Python 3.10 or later, with no dependencies. It discovers an aSecret server, pairs with a person's own server through OAuth with PKCE, offers private save and form links, and makes asks for a person's details. The person decides in their browser, and the agent learns only the outcome, never the detail.

It isn't on PyPI yet, so install it from GitHub:

```sh
pip install "asecret-sdk @ git+https://github.com/asecret-org/clients.git#subdirectory=python"
```

An agent linked to its person on asecret.sh (`asecret link`) asks through api.asecret.sh with its own token:

```python
import os
import uuid
from asecret_sdk import ASecretServer

agent = ASecretServer("https://api.asecret.sh").connect(access_token=os.environ["ASECRET_TOKEN"])
ask = agent.request_save("postal_address", idempotency_key=str(uuid.uuid4()))
print(ask["review_url"])  # show this to the person, then read agent.status(ask["request_id"])
```

api.asecret.sh takes `request_save` and `request_setup`, with `status` and `cancel`. The rest needs the person's own aSecret server, one they run themselves: pairing (`pair_local`), private save and form links, the directory, deliveries to merchants, order status and payment methods. This package has no crypto module yet, so it can't read or write an agent's secrets. For those, use the [aSecret CLI](https://github.com/asecret-org/cli).

Build a wheel here with `python3 -m pip wheel . --no-deps`. Run the tests with `python3 tests/test_sdk.py --source`. The package and its tests are kept in step with aSecret's own server, so send changes as issues. [Changelog](https://github.com/asecret-org/clients/blob/main/CHANGELOG.md) · [Protocol](https://github.com/asecret-org/protocol)

MIT License. Part of [aGroup](https://agroup.sh), with [aMessage](https://amessage.sh), [aBeacon](https://abeacon.sh), [aFile](https://afile.sh) and [aSecret](https://asecret.sh).
