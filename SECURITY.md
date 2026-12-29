# Security Policy

## Supported Versions

Security fixes are applied to the latest commit on the `main` branch.

| Version / Branch | Supported |
|---|---|
| `main` | :white_check_mark: |

## Security Design Notes

OpenResearch AI is designed to be **local-first and privacy-conscious**:

- **No external LLM keys required:** Local AI generation uses Ollama bound to `localhost` / `127.0.0.1` / `::1` only.
- **Keyword-only search:** In `web` and `ollama_web` modes, only extracted keywords are sent to OpenAlex, Crossref, or Semantic Scholar.
- **Allowlisted source links:** Returned URLs are validated against `https://` and trusted scholarly hosts (`doi.org`, `openalex.org`, `semanticscholar.org`, `arxiv.org`).
- **Keep `.env` private:** Never commit `.env`, database credentials, or `data/` files to version control.
- **Local binding:** By default, bind `uvicorn app.main:app` to `127.0.0.1` as the demo UI does not include authentication.

## Reporting a Vulnerability

Please **do not** open a public GitHub issue for security vulnerabilities.

Instead, report vulnerabilities privately via:
1. **GitHub Security Advisories:** Use the **Security → Advisories → Report a vulnerability** button on this repository.
2. **Email:** Contact `nareshsakthivel2005@gmail.com` with steps to reproduce and potential impact.

You can expect an initial response within **72 hours**, and we will coordinate disclosure once a fix is verified.
