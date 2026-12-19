"""ash_core — stdlib-only helpers shared by the ASH base hooks.

No third-party dependencies, so the hooks run under the system `python`
without a virtualenv. Signing is HMAC (pilot); Enterprise upgrades to
asymmetric signing where the private key never touches the dev machine.
"""
__version__ = "0.1.0"
