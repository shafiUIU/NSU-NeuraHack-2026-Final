"""Zero-dependency test runner compatible with standard Python and pytest suites."""

from __future__ import annotations

import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "tests") not in sys.path:
    sys.path.insert(0, str(ROOT / "tests"))

import test_api  # noqa: E402
import test_ingest  # noqa: E402
import test_roles_and_scenarios  # noqa: E402


def main() -> int:
    passed = 0
    failed = 0
    for mod in (test_ingest, test_roles_and_scenarios, test_api):
        for attr in sorted(dir(mod)):
            if not attr.startswith("test_"):
                continue
            fn = getattr(mod, attr)
            try:
                fn()
                print(f"PASS  {mod.__name__}.{attr}")
                passed += 1
            except Exception as exc:
                print(f"FAIL  {mod.__name__}.{attr}: {exc}")
                traceback.print_exc()
                failed += 1
    print(f"\nResult: {passed} passed, {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
