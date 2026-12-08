"""Allow running nasctl as python -m nasctl."""

from nasctl.cli import main

raise SystemExit(main())
