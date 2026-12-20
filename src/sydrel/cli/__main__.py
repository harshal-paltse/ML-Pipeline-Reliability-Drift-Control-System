"""Allow `python -m sydrel.cli` execution without double-import warning."""

from sydrel.cli.app import main

if __name__ == "__main__":
    main()
