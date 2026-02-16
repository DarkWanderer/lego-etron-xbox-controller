"""Allow running the package with `python -m lego_etron`."""

import asyncio

from lego_etron.app import run

if __name__ == "__main__":
    asyncio.run(run())
