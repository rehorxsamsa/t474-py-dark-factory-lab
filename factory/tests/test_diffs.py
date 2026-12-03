import pytest

from core.diffs import PatchError, apply_patch, split_diff

ORIGINAL = "def round_czk(amount):\n    return round(amount, 2)\n\n\ndef other():\n    pass\n"

DIFF = """diff --git a/shop/pricing.py b/shop/pricing.py
index 92843fa..19a3d48 100644
--- a/shop/pricing.py
+++ b/shop/pricing.py
@@ -1,2 +1,4 @@
+from decimal import Decimal
+
 def round_czk(amount):
-    return round(amount, 2)
+    return float(Decimal(str(amount)).quantize(Decimal("0.01")))
diff --git a/tests/test_round.py b/tests/test_round.py
new file mode 100644
index 0000000..eaf5ce1
--- /dev/null
+++ b/tests/test_round.py
@@ -0,0 +1,2 @@
+def test_round():
+    assert True
diff --git a/shop/old.py b/shop/old.py
deleted file mode 100644
index 1111111..0000000
--- a/shop/old.py
+++ /dev/null
@@ -1 +0,0 @@
-x = 1
"""


def test_split_diff_reads_paths_and_kinds() -> None:
    patches = split_diff(DIFF)

    assert [(p.path, p.is_new, p.is_deleted) for p in patches] == [
        ("shop/pricing.py", False, False),
        ("tests/test_round.py", True, False),
        ("shop/old.py", False, True),
    ]


def test_apply_patch_to_modified_file_keeps_the_rest() -> None:
    patch = split_diff(DIFF)[0]

    assert apply_patch(ORIGINAL, patch) == (
        "from decimal import Decimal\n\n"
        "def round_czk(amount):\n"
        '    return float(Decimal(str(amount)).quantize(Decimal("0.01")))\n'
        "\n\ndef other():\n    pass\n"
    )


def test_apply_patch_creates_and_deletes_files() -> None:
    _, new, deleted = split_diff(DIFF)

    assert apply_patch("", new) == "def test_round():\n    assert True\n"
    assert apply_patch("x = 1\n", deleted) is None


def test_apply_patch_without_trailing_newline() -> None:
    diff = """diff --git a/a.py b/a.py
--- a/a.py
+++ b/a.py
@@ -1 +1 @@
-x = 1
\\ No newline at end of file
+x = 2
\\ No newline at end of file
"""
    assert apply_patch("x = 1", split_diff(diff)[0]) == "x = 2"


def test_apply_patch_rejects_wrong_context() -> None:
    with pytest.raises(PatchError, match="nesedí"):
        apply_patch("something else\n", split_diff(DIFF)[0])
