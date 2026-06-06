# Security Policy

## Reporting a vulnerability

Please **do not** open a public GitHub issue for security vulnerabilities.

Instead, report them privately through GitHub's
[private vulnerability reporting](https://github.com/Prhmma/Lexoroute/security/advisories/new),
or email the maintainer directly at **prhmma@gmail.com**. Include:

- a description of the issue and its impact,
- steps to reproduce (a proof of concept if possible),
- any suggested remediation.

You can expect an initial acknowledgement within a few days. Once the issue is
confirmed and fixed, we're happy to credit you in the release notes unless you
prefer to remain anonymous.

## Scope

Lexoroute is a hobby/educational project. The most relevant areas:

- The public API (`/api/etymology`) and its rate limiting.
- Handling of the optional `OPENAI_API_KEY` and Neo4j credentials — these live in
  `.env` and must never be committed.
- The AI source, which sanitises and caps user input before sending it to the
  model.

## Supported versions

This project follows a rolling release on `main`. Security fixes are applied to
`main` and the latest deployed image only.
