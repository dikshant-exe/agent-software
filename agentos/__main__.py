"""AgentOS CLI entry point for `python -m agentos`."""

from .cli import main
import sys

if __name__ == "__main__":
    sys.exit(main())
