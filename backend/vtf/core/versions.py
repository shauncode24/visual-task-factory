"""Generator, renderer, and runtime library version metadata."""

from __future__ import annotations

import cv2
import matplotlib
import numpy
import PIL
import shapely

GENERATOR_VERSION = "1.0"
RENDERER_VERSION = "1.0"


def library_versions() -> dict[str, str]:
    """Return version strings for the core rendering and geometry libraries."""
    return {
        "matplotlib": matplotlib.__version__,
        "numpy": numpy.__version__,
        "shapely": shapely.__version__,
        "pillow": PIL.__version__,
        "opencv": cv2.__version__,
    }
