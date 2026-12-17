"""Markdown rendering pipeline. The shared design package is imported by path."""

import sys

import config

if str(config.HYPERKIT_PYTHON_DIR) not in sys.path:
    sys.path.append(str(config.HYPERKIT_PYTHON_DIR))
