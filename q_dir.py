"""Compatibility entry point, including legacy module attributes and mocks."""
import sys
import pyquaddir
from pyquaddir import main

if __name__ == "__main__":
    main()
else:
    sys.modules[__name__] = pyquaddir
