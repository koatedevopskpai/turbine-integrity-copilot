"""Blade image inspection, run as a separate A2A service."""

import os

# The A2A SDK traces many of its internals by default. This project makes its own spans.
os.environ.setdefault("OTEL_INSTRUMENTATION_A2A_SDK_ENABLED", "false")
