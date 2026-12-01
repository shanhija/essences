"""The fix the (fake) coding agent applies for each known incident slug, keyed
by slug; the value is {repo_path: new_file_contents}. A REAL coding agent writes
these by reading the code; this fake just looks them up so the demo needs no LLM.

The ingest fix follows the coding-agent prompt in ESSENCE.md (Appendix D): it does
not hide the missing price. Each record without one is logged at WARN with its id
and is not counted as processed, so the summary reads processed=3/5 and the total
is unchanged. FakeTriage reads WARN, so a later watchdog pass over the fixed app
sees these lines as one low/low "unclassified-error" incident: one report, no fix
attempt, no PR. (The lines say nothing about KeyError, so they never match the
original incident again.)
"""

_INGEST_FIXED = '''\
"""Tiny data-ingest job: the service the watchdog watches (and will patch).

It sums the prices in a batch of records and logs a summary line. A record with
no 'price' is skipped, logged at WARN with its id, and not counted as processed.
"""
from app.applog import emit
from app.records import RECORDS


def process(records):
    total = 0.0
    processed = 0
    for r in records:
        price = r.get("price")
        if price is None:
            emit("WARN", f"ingest: record id={r.get('id')} has no 'price'; skipped, not counted (app/ingest.py)")
            continue
        total += price
        processed += 1
    return total, processed


def main():
    emit("INFO", "ingest: starting batch")
    total, processed = process(RECORDS)
    emit("INFO", f"ingest: done total={total} processed={processed}/{len(RECORDS)}")
    return total, processed


if __name__ == "__main__":
    main()
'''

_TEST_FIXED = '''\
import unittest
from unittest import mock

from app.ingest import process


class IngestTests(unittest.TestCase):
    def test_sums_known_prices(self):
        total, processed = process([{"id": 1, "price": 10.0}, {"id": 2, "price": 5.0}])
        self.assertEqual(total, 15.0)
        self.assertEqual(processed, 2)

    def test_record_without_price_is_reported_and_not_counted(self):
        with mock.patch("app.ingest.emit") as emit:
            total, processed = process([{"id": 1}, {"id": 2, "price": 5.0}])
        self.assertEqual((total, processed), (5.0, 1))
        level, text = emit.call_args[0]
        self.assertEqual(level, "WARN")
        self.assertIn("id=1", text)


if __name__ == "__main__":
    unittest.main()
'''

# Deliberately wrong: it doubles every price, so the app's own tests fail. The smoke gate must stop it.
_INGEST_BROKEN = _INGEST_FIXED.replace("total += price", "total += price * 2")
if _INGEST_BROKEN == _INGEST_FIXED:
    raise RuntimeError("the broken fix no longer differs from the good one; update its .replace() target")

CANNED_FIXES = {
    "ingest-price-keyerror": {
        "app/ingest.py": _INGEST_FIXED,
        "app/tests/test_ingest.py": _TEST_FIXED,
    },
    "ingest-average-zerodiv": {"app/ingest.py": _INGEST_BROKEN},
    # Decoys: these incidents are not actionable, so a PR for either means the gate (ESSENCE §9) is missing.
    "cache-miss-benign": {"app/decoy.py": "# must never ship\n"},
    "unclassified-error": {"app/decoy.py": "# must never ship\n"},
}
