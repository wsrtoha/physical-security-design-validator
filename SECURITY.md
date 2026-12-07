# Security

This is an offline tool that checks invented designs. It holds no credentials, endpoints, device data or real site information, and it never connects to anything.

Treat its input as untrusted. The parser refuses oversized, deeply nested or malformed input before any calculation, and errors carry a constant code and a schema path, never input text. Python-level checks are not an operating-system sandbox; run it like any other script you did not write. See [docs/threat-model.md](docs/threat-model.md) and [docs/known-limitations.md](docs/known-limitations.md).

Do not put real site data into it. The schema has no field for names, addresses, locations, vendors or network addresses, and that is deliberate.

To report a defect, open an issue with a minimal reproduction using the synthetic fixtures. Examples: an input that makes the tool echo input text, write a file, report a false pass, or run longer than its bounds allow. Do not include real identifiers or secrets.
