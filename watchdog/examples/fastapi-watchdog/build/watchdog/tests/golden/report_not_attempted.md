Subject: [watchdog][high] missing-key-500 — not_attempted

# [high] missing-key-500 (incident #7)

**Summary:** GET of a missing key returns 500
**Severity / confidence:** high / high
**Occurrences:** 5 · first seen 2027-01-15 08:00:00Z · last seen 2027-01-15 08:01:40Z
**Root-cause hypothesis:** STORE[key] without a check
**Suspected files:** app/main.py

## Sample lines (redacted)
```
ERROR kvstore unhandled error on GET /items/<key>
```

## Fix outcome: `not_attempted`
Actionable, but no fix attempt could start. See the reason.

**Reason:** fix-attempt budget exhausted

**Bot branch:** `bot/missing-key-500-abcd1234`

---
Models: triage `m-triage`, coding agent `m-agent`

attachments: []
