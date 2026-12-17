"""Allow ``python -m lowgear``."""

from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())
