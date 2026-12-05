"""Module entrypoint for `python -m portledger`."""

import sys
from portledger.cli import main

if __name__ == "__main__":
    sys.exit(main())
