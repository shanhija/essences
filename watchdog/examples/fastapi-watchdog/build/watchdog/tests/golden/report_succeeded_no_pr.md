Subject: [watchdog][high] missing-key-500 — succeeded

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

## Fix outcome: `succeeded`
A tested fix was drafted. Review it.

**Smoke gate:** passed

**No new PR because:** auto-PR is off; the tested diff is attached to this report

**Bot branch:** `bot/missing-key-500-abcd1234`

## Diff
```
diff --git a/app/main.py b/app/main.py
+fix

```

## Agent narrative
Return 404.

---
Models: triage `m-triage`, coding agent `m-agent`

attachments: ['incident-7.patch']
