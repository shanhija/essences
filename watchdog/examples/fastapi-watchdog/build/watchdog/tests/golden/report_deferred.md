Subject: [watchdog][high] missing-key-500 — deferred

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

## Fix outcome: `deferred`
The agent deliberately made no change (too big, or the bug is elsewhere). Read its plan.

**Bot branch:** `bot/missing-key-500-abcd1234`

## Agent narrative
Problem: …
Approach: …
Why deferred: needs a migration.

---
Models: triage `m-triage`, coding agent `m-agent`

attachments: []
