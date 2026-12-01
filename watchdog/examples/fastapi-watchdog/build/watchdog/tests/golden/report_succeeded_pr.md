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

**Pull request:** https://code/pr/3

**Remedy dedup:** new

**Bot branch:** `bot/missing-key-500-abcd1234`

## Diff
```
diff --git a/app/main.py b/app/main.py
+fix

```

## Agent narrative
Return 404.

## Agent log (tail — full log attached)
```
[assistant] hi
[assistant] hi
[assistant] hi
```

---
Models: triage `m-triage`, coding agent `m-agent` · run: turns=9 cost_usd=0.43

attachments: ['incident-7-agent.log', 'incident-7.patch']
