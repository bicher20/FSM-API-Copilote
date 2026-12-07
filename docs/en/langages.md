# Your language

[← Back to the README](../../README.en.md) · 🇫🇷 [Français](../langages.md)

Want code in **your** language, not Python? The copilot hands you a ready-made client.

| Python | JavaScript | TypeScript | Java / Kotlin | C# / .NET | PHP | Go | Ruby | Shell | PowerShell |
|---|---|---|---|---|---|---|---|---|---|
| ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |

One dependency-free client per language, **same contract** (errors by code, retries on 502/504 only,
`scheduleOrFallback` fallback, test environment), each one **tested on every commit** against the sandbox. The
skill detects your project's language and tailors its advice to your ecosystem (Spring, ASP.NET, Laravel, Rails,
Django, NestJS…).

```bash
nomadia snippet --detect .            # detects your project's language and gives you the client
nomadia snippet --lang java           # or pick one: java, csharp, php, go, ruby, typescript…
```

Details and the shared contract: [`skill/snippets/README.md`](../../skill/snippets/README.md).

## OpenAPI and Postman

An OpenAPI specification and a Postman collection (identical to the official OpenAPI in the documentation,
checked every week, and to the skill's validator) live in `skill/reference/`:
[`openapi-v1.json`](../../skill/reference/openapi-v1.json) and
[`nomadia.postman_collection.json`](../../skill/reference/nomadia.postman_collection.json). Use them to generate an
SDK (Java, .NET…) or to test by hand. `nomadia openapi` regenerates them.
