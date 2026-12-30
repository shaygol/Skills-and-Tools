#!/usr/bin/env python3
"""Run every job-kit test with one command. Standard library only.

    python tests/run_tests.py                     # finds ../job-kit.config.md, ../job-kit.zip and <jobs>/Triage
    python tests/run_tests.py --config PATH --zip PATH --results DIR [--results DIR ...]
    python tests/run_tests.py --no-personal       # only the generic checks (what CI or a fresh clone runs)
    python tests/run_tests.py -k leaks            # only tests whose name matches

Three groups: test_leaks (personal data in the skill, the repository and the zip), test_data (rail
data, config schema, docs, the user's config and Triage results) and test_scripts (each script on
fake fixtures and local mock servers, no network). Personal values are read at run time and never
printed in full.
"""
import argparse, os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", help="your job-kit.config.md (default: next to the skill folder)")
    ap.add_argument("--zip", help="the packaged skill to check (default: job-kit.zip next to the skill folder)")
    ap.add_argument("--results", action="append", help="a Triage result folder (repeatable; default: <jobs folder>/Triage/*)")
    ap.add_argument("--no-personal", action="store_true", help="skip everything that reads your own files")
    ap.add_argument("-k", dest="pattern", help="run only tests whose id contains this text")
    ap.add_argument("-v", action="store_true", help="list every test")
    a = ap.parse_args()

    if a.no_personal:
        os.environ.update(JOBKIT_CONFIG="none", JOBKIT_ZIP="none", JOBKIT_RESULTS="none")
    if a.config:
        os.environ["JOBKIT_CONFIG"] = os.path.abspath(a.config)
    if a.zip:
        os.environ["JOBKIT_ZIP"] = os.path.abspath(a.zip)
    if a.results:
        os.environ["JOBKIT_RESULTS"] = os.pathsep.join(os.path.abspath(r) for r in a.results)
    sys.dont_write_bytecode = True  # no __pycache__ in the skill folder
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8", errors="replace")
        except AttributeError:
            pass
    sys.path.insert(0, HERE)
    import helpers as h

    cfg = h.config_path()
    print("job-kit tests")
    print(f"  skill folder: {h.SKILL}")
    print(f"  personal config: {'found' if cfg else 'none (personal checks skipped)'}")
    print(f"  zip: {os.path.basename(h.zip_path()) if h.zip_path() else 'none'}")
    print(f"  Triage result folders: {len(h.result_dirs())}\n")

    suite = unittest.defaultTestLoader.discover(HERE, pattern="test_*.py", top_level_dir=HERE)
    if a.pattern:
        def flat(s):
            for t in s:
                yield from (flat(t) if isinstance(t, unittest.TestSuite) else [t])
        suite = unittest.TestSuite(t for t in flat(suite) if a.pattern.lower() in t.id().lower())
    res = unittest.TextTestRunner(verbosity=2 if a.v else 1, buffer=True).run(suite)  # output of failing tests only

    w = h.warnings()
    if w:
        print(f"\nWarnings ({len(w)}, not failures):")
        for x in w:
            print("  - " + x)
    if not res.wasSuccessful():
        print("\nFAILED: see above.")
    elif not res.testsRun:
        print("\nFAILED: no test matches.")
        return 1
    else:
        print(f"\nOK: {res.testsRun - len(res.skipped)} checks passed" + (f", {len(res.skipped)} skipped." if res.skipped else "."))
    if not cfg:
        print("Your own values were NOT checked for leaks: no personal config. Pass --config PATH to check them.")
    return 0 if res.wasSuccessful() else 1


if __name__ == "__main__":
    sys.exit(main())
