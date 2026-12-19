import os
import sys

# Make the hooks' ash_core package importable from the tests.
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "hooks"))
