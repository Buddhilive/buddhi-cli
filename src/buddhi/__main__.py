"""Module entrypoint for `python -m buddhi` (used by OS service manifests)."""

from __future__ import annotations

from buddhi.cli.app import main

if __name__ == "__main__":
    main()
