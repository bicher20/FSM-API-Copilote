---
agentTools:
  projectIndex: https://scheduler-json-api.readme.io/llms.txt
---

# API keys

Create, use and manage the API keys that authenticate your requests.

Every request must include your API key in the `x-api-key` header:

```bash
curl -X POST https://scheduler-api.nomadia-app.com/api/v1/schedule \
  -H "x-api-key: YOUR_API_KEY" \
  -H "Content-Type: application/json" \
  -d @request.json
```

## Create a key

1. Sign in to the **Nomadia Portal Scheduler**: <https://scheduler-api.nomadia-app.com/dashboard>
2. Go to **Settings** → **API keys** and create a key. Give it a name that tells you where it is used (e.g. "Production ERP").
3. Copy the key right away: it is shown **only once**. Only a fingerprint is stored on our side, so a lost key cannot be recovered — create a new one.

## Manage your keys

* Up to **5 keys** per account. Blocked keys count towards this limit; delete a key to free a slot.
* **Block** a key to suspend it temporarily, and unblock it at any time.
* **Delete** a key you no longer use: it stops working immediately.
* Each call is recorded against the key that made it, so you can follow usage per key in the portal.

## Keep your key secret

* Call the API from your server, never from a browser or mobile app.
* Do not commit keys to source control: store them in environment variables or a secret manager.
* If a key may have leaked, delete it and create a new one.

## Errors

| Status | `code`               | Meaning                                                                      |
| ------ | -------------------- | ---------------------------------------------------------------------------- |
| `401`  | `invalid_api_key`    | The `x-api-key` header is missing, or the key is unknown, blocked or deleted |
| `402`  | `trial_no_credits`   | The key is valid but the trial account has no credits left                   |
| `403`  | `account_blocked`    | The key is valid but the account is blocked                                  |
| `403`  | `trial_expired`      | The key is valid but the account's trial period has ended                    |
| `403`  | `subscription_ended` | The key is valid but the account's cancelled subscription has ended          |
