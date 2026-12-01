from watchdog.fingerprint import (bot_branch, changed_files, incident_fingerprint, line_fingerprint, normalize,
                                  normalize_diff, parse_diff, patch_fingerprint, slugify)


def test_mandated_cases():
    assert normalize("GET https://api.example.com/v1/x?y=1 failed") == "GET https://api.example.com/<PATH> failed"
    assert normalize('{"status":500,"path":"/items/9","error":"KeyError"}') == \
        '{"status":500,"path":"<PATH>","error":"KeyError"}'
    assert normalize("2026-06-17 13:15:00,123 ERROR boom") == "<TS> ERROR boom"


def test_volatile_details_collide():
    pairs = [
        ("2026-05-26T10:00:01Z retry /sensors/28191/days?date=2026-05-26",
         "2026-05-27T11:22:33.123+02:00 retry /sensors/4/days?date=2026-05-27"),
        ("job 3f2b8c1e-1111-4a4a-9b9b-0123456789ab failed", "job 00000000-aaaa-4bbb-8ccc-dddddddddddd failed"),
        ("conn from 10.0.0.1 refused", "conn from 192.168.17.254 refused"),
        ('File "/srv/app/main.py", line 12, in get_item', 'File "/home/x/app/main.py", line 99, in get_item'),
        ("object at 0x7f3a2b1c refused", "object at 0xdeadbeef refused"),
        ("user_id=1234567 not found", "user_id=7654321 not found"),
        ("at 1717171717 tick", "at 1717171717123 tick"),
        ("job_123456 failed", "job_999999 failed"),
        ("bad line 7 in config", "bad line 812 in config"),
        ("load app/models/user.py failed", "load lib/other/thing.py failed"),
    ]
    for a, b in pairs:
        assert line_fingerprint(a) == line_fingerprint(b), (normalize(a), normalize(b))


def test_different_lines_differ():
    assert line_fingerprint("KeyError: 'x' in get_item") != line_fingerprint("ValueError: bad in get_item")
    assert line_fingerprint("GET /healthz 500") != line_fingerprint("GET /readyz 500")  # 1 segment: kept


def test_idempotent():
    samples = ["2026-06-17 13:15:00,123 ERROR unhandled error on GET /items/order-99",
               "GET https://api.example.com/v1/x?y=1 failed at 10.1.2.3 job_123456 0xff",
               'File "/srv/app/main.py", line 12, in get_item']
    for s in samples:
        assert normalize(normalize(s)) == normalize(s)


def test_timestamp_before_date():
    assert normalize("2026-06-17T13:15:00Z x") == "<TS> x"
    assert normalize("on 2026-06-17 x") == "on <DATE> x"


def test_url_path_not_rematched_and_bare_host_kept():
    assert normalize("see https://example.com now") == "see https://example.com now"
    assert normalize("GET https://h.io/a/b/c") == "GET https://h.io/<PATH>"
    assert "Attempt 1/3" in normalize("Attempt 1/3 failed")


def test_multiline_traceback_collapses():
    a = "2026-06-17 13:15:00,123 ERROR kvstore unhandled error on GET /items/a-1\nTraceback:\n  File \"/srv/app/main.py\", line 9"
    b = "2026-06-18 01:02:03,999 ERROR kvstore unhandled error on GET /items/b-2\nTraceback:\n  File \"/x/app/main.py\", line 10"
    assert line_fingerprint(a) == line_fingerprint(b)


def test_incident_fingerprint_stable():
    assert incident_fingerprint(["b", "a", "a"]) == incident_fingerprint(["a", "b"])
    assert incident_fingerprint(["a"]) != incident_fingerprint(["a", "b"])


DIFF_A = """diff --git a/app/main.py b/app/main.py
index 1111111..2222222 100644
--- a/app/main.py
+++ b/app/main.py
@@ -10,6 +10,8 @@ def f():
 context line
-    return STORE[key]
+    if key not in STORE:
+        raise HTTPException(404)
+    return STORE[key]
"""

DIFF_A_SHIFTED_REINDENTED = """diff --git a/app/main.py b/app/main.py
index 3333333..4444444 100644
--- a/app/main.py
+++ b/app/main.py
@@ -40,6 +40,8 @@ def g():
 other context
-        return STORE[key]
+        if key   not in STORE:
+            raise HTTPException(404)
+        return STORE[key]
"""

DIFF_A_RENAMED = DIFF_A.replace("key", "k")


def test_patch_fingerprint_robust_but_exact():
    assert patch_fingerprint(DIFF_A) == patch_fingerprint(DIFF_A_SHIFTED_REINDENTED)
    assert patch_fingerprint(DIFF_A) != patch_fingerprint(DIFF_A_RENAMED)
    assert "@@" in normalize_diff(DIFF_A) and "index" not in normalize_diff(DIFF_A)


def test_parse_diff():
    d = DIFF_A + """diff --git a/app/tests/test_x.py b/app/tests/test_x.py
new file mode 100644
--- /dev/null
+++ b/app/tests/test_x.py
@@ -0,0 +1,2 @@
+def test_x():
+    assert True
"""
    files = parse_diff(d)
    assert [f.path for f in files] == ["app/main.py", "app/tests/test_x.py"]
    assert (files[0].added, files[0].removed, files[0].changed_lines) == (3, 1, 3)
    assert changed_files(d) == ["app/main.py", "app/tests/test_x.py"]


def test_slugify_and_branch():
    assert slugify("Missing Key -> 500!!") == "missing-key-500"
    assert slugify("") == "incident"
    assert slugify("---") == "incident"
    long = slugify("a" * 10 + "-" + "b" * 25 + "-" + "c" * 20)
    assert len(long) <= 40 and not long.endswith("-") and long == "a" * 10 + "-" + "b" * 25
    assert bot_branch("Missing key 500", "abcdef0123456789") == "bot/missing-key-500-abcdef01"
    assert bot_branch("x", "f" * 64) == bot_branch("x", "f" * 64)
    import re
    for s in ["../../etc", "a b\tc", "ÜnïCödé", "x" * 200, "refs/heads/main", "@{-1}"]:
        b = bot_branch(s, "0" * 64)
        assert re.fullmatch(r"bot/[a-z0-9-]+-0{8}", b), b
