#!/usr/bin/env python3
"""Run the toolkit smoke checks."""
import sys
from run_phase5 import main

if __name__ == "__main__":
    sys.argv.append("--smoke")
    main()
