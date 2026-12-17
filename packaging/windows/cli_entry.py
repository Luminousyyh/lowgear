"""Console entry point for the portable CLI."""

import multiprocessing
import sys

from lowgear.cli import main

if __name__ == "__main__":
    multiprocessing.freeze_support()
    for stream in (sys.stdout, sys.stderr):
        if stream and not stream.isatty():
            stream.reconfigure(encoding="utf-8")
    sys.exit(main())
