"""Allow running the CLI with ``python -m cachonomics``."""

import sys

from cachonomics.cli import main

if __name__ == "__main__":
    sys.exit(main())
