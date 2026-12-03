#!/usr/bin/env python3
"""Run the lessons skill's tests. Standard library only; touches only temporary folders.

    python tests/run_tests.py
"""
import argparse, os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-personal", action="store_true", help="accepted for the repository runner; no effect")
    ap.add_argument("-v", action="store_true", help="list every test")
    a = ap.parse_args()
    sys.dont_write_bytecode = True
    suite = unittest.defaultTestLoader.discover(HERE, pattern="test_*.py", top_level_dir=HERE)
    ok = unittest.TextTestRunner(verbosity=2 if a.v else 1).run(suite).wasSuccessful()
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
