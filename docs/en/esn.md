# IT services firms and integrators

[← Back to the README](../../README.en.md) · 🇫🇷 [Français](../esn.md)

What matters to you: quick estimates, breaking nothing on the client side, reusable work.

## The path

```bash
nomadia fit                          # 2 min: API v1, adaptations, or full offer?
nomadia estimate /client-repo        # heuristic effort range + signals outside v1 (--md for a proposal)
nomadia scan /client-repo            # integration mode: scan the client repository (read-only)
nomadia adapter …                    # generate the adapter (off / shadow / on + fallback)
nomadia report journal.jsonl         # after a shadow trial: one-page report (--md), criteria for switching to `on`
```

[Integration mode](../../skill/reference/integration-mode.md) (in French) plugs into the client's app safely:
generated adapter, shadow mode, fallback, test account by default, tests against the local sandbox
(`nomadia sandbox`). Nothing existing is changed on the client side apart from one call site.

Large volumes: `nomadia split` splits a payload with > 50 resources / 2,000 jobs into batches by area. Optimisation
does not cross batches: the loss is stated upfront, so tell the client.

The client in the project's language (Java, C#, PHP, Go…): [langages.md](langages.md).

## Distributing the skill to a client

A client can receive this repository as it is: nothing outside `skill/` (including `internal/`) is ever installed
on their side. Rules: **one API key per client, never shared** (no hard-coded key in this repository); **give the
exact version** (`version:` in `skill/SKILL.md`, entry in [`CHANGELOG.md`](../../skill/CHANGELOG.md)); the client
uses their own agent. Their getting-started guide (in French): [skill/ONBOARDING.md](../../skill/ONBOARDING.md).

```bash
python scripts/package_for_client.py --client "Client name"   # → dist/<client>-v<version>.zip
```
