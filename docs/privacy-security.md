# Privacy and security

Agent traces can contain personal data, secrets and business information. The
defaults assume that.

## Controls

| Control | Default |
|---|---|
| Prompts, responses, tool payloads and retrieved text | Dropped by the SDK and again by the server |
| Model reasoning or "thinking" text | Never stored, even with content capture on |
| Known secret formats: API keys, tokens, private keys, passwords in URLs | Redacted |
| Fields with names such as `password` or `authorization` | Redacted |
| Email addresses | Redacted |
| Network | Listens on this machine only. Another address needs a token. |
| Host header | Must be on the allowed list, which blocks DNS rebinding |
| Requests from other websites | Writes with a foreign `Origin` are refused |
| Request size | Limited before and after decompression |
| Retention | 30 days |
| Held-out cases | Hidden in the API and dashboard |
| Tool arguments from a model | Validated before the tool runs |
| Spending | Budget of zero |

## Limits

- **Pattern matching misses things.** Unusual secrets, names, addresses and phone numbers are not recognised. The only reliable way to keep data out of traces is not to capture it.
- **Run files contain full answers.** Files from `traceeval run -o`, and the same runs in the database, are not redacted. Evaluation needs the real text.
- **One shared token.** There are no users, roles or audit log. Anyone with the token can read, delete and label.
- **No encryption.** The server speaks plain HTTP and the database is a plain file. Use a TLS proxy and disk encryption.
- **Prompt injection.** The included agents use synthetic tools. Fencing the judge's input reduces manipulation and does not prevent it.
- **No external audit.** Nobody independent has reviewed this code.

Use synthetic or explicitly approved data in demonstrations. Everything in this
repository is synthetic.

To report a vulnerability, see
[SECURITY.md](https://github.com/MiladMohammadi-AI/trace-eval/blob/main/SECURITY.md).
