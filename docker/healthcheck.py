#!/usr/bin/env python3
"""Passive liveness only: presence of the non-zombie Buzz harness process."""
from pathlib import Path
import sys


def harness_running(proc=Path('/proc')):
    for entry in proc.iterdir():
        if not entry.name.isdecimal():
            continue
        try:
            if (entry / 'comm').read_text().strip() != 'buzz-acp':
                continue
            state = (entry / 'status').read_text().split('State:', 1)[1].splitlines()[0].strip()
            if state and not state.startswith('Z'):
                return True
        except (OSError, IndexError):
            continue  # A process may exit between reads.
    return False


if __name__ == '__main__':
    sys.exit(0 if harness_running() else 1)
