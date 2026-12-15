#!/usr/bin/env python3
"""Application entry point for cpupower-gtk"""
import sys

import init_gi  # noqa: F401, E402
from main import CpupowerApp  # noqa: E402

if __name__ == "__main__":
    app = CpupowerApp()
    sys.exit(app.run(sys.argv))
