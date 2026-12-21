# Kelvin Support Copilot

Small, local, deterministic triage for the supplied client brief, 24-message inbox, and 13-ticket export. It uses only the Python standard library and never sends email.

## Run

From this directory, run:

```bash
python main.py
```

The program reads `data/client-inbox.json` and writes one structured, redacted result per email to `output/results.json`.

## Tests

```bash
python -m unittest discover -s tests -v
```

Ticket matching normalizes only complete five-digit `SR` identifiers; it does not guess incomplete IDs. Ticket status drafts are withheld when the export is older than one day. Refunds, cancellations, safety reports, complaints, sensitive documents, unmatched IDs, and out-of-scope requests are routed for human review. Redaction covers common email, phone, and Aadhaar-like patterns; it is not a substitute for secure handling of the original input file. Treat the export as historical data and verify live status before replying.
