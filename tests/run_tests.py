#!/usr/bin/env python3
"""Repository-wide checks. Standard library only.

    python tests/run_tests.py                 # privacy checks over every published file
    python tests/run_tests.py --terms PATH    # use this private terms file
    python tests/run_tests.py --no-personal   # generic checks only (what CI runs)
    python tests/run_tests.py --skills        # also run each skill's own tests/run_tests.py

The private terms file holds one term per line (names, employers, cities, phone numbers, project
names) and lives outside the repository. By default it is private-terms.txt next to the
repository folder, or ~/.config/skills-and-tools/private-terms.txt.
"""
import argparse, os, subprocess, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--terms", help="private terms file (default: see above)")
    ap.add_argument("--no-personal", action="store_true", help="skip the private terms check")
    ap.add_argument("--skills", action="store_true", help="also run every <skill>/tests/run_tests.py")
    ap.add_argument("-v", action="store_true", help="list every test")
    a = ap.parse_args()

    if a.no_personal:
        os.environ["PRIVATE_TERMS"] = "none"
    elif a.terms:
        os.environ["PRIVATE_TERMS"] = os.path.abspath(a.terms)
    sys.dont_write_bytecode = True
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8", errors="replace")
        except AttributeError:
            pass
    sys.path.insert(0, HERE)
    import test_privacy as t

    p = t.private_terms_path()
    print("Repository privacy checks")
    print(f"  files checked: {len(t.published_files())}")
    print(f"  private terms: {'found' if p else 'none (generic checks only)'}\n")
    suite = unittest.defaultTestLoader.discover(HERE, pattern="test_*.py", top_level_dir=HERE)
    ok = unittest.TextTestRunner(verbosity=2 if a.v else 1).run(suite).wasSuccessful()

    if a.skills:
        for d in sorted(os.listdir(REPO)):
            runner = os.path.join(REPO, d, "tests", "run_tests.py")
            if os.path.isfile(runner):
                print(f"\n== {d} ==")
                args = [sys.executable, runner] + (["--no-personal"] if a.no_personal else [])
                ok = subprocess.run(args, cwd=os.path.join(REPO, d)).returncode == 0 and ok

    print("\nOK: nothing private found." if ok else "\nFAILED: see above.")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
