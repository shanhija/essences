"""Run the command-line tool: `python3 -m crm <command> ...`."""

import sys

from .cli import main

sys.exit(main())
