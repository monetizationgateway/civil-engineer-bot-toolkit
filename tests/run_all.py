#!/usr/bin/env python3
"""Runs every test_* function in tests/ without needing pytest:  python tests/run_all.py [-k substring]"""
import glob, importlib, os, sys, time, traceback
class Skipped(Exception):
    """A test that cannot run because an optional (e.g. GPL) dependency is missing."""
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
def main():
    key = sys.argv[sys.argv.index('-k') + 1] if '-k' in sys.argv else ''
    ok = bad = skipped = 0
    for f in sorted(glob.glob(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'test_*.py'))):
        mod = importlib.import_module(os.path.basename(f)[:-3])
        for n in sorted(dir(mod)):
            if n.startswith('test_') and key in n:
                t = time.time()
                try: getattr(mod, n)(); ok += 1; print(f'PASS {mod.__name__}.{n} ({time.time() - t:.1f}s)')
                except Skipped as e: skipped += 1; print(f'SKIP {mod.__name__}.{n} ({e})')
                except Exception: bad += 1; print(f'FAIL {mod.__name__}.{n}'); traceback.print_exc()
    print(f'\n{ok} passed, {bad} failed, {skipped} skipped'); return 1 if bad else 0
if __name__ == '__main__': sys.exit(main())
