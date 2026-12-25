"""One pass through local OPUS at most, without sharing context between sessions."""

import time

from . import semantic
from .evidence import Gate
from .profiles import kind
from .refined import Pilot


def render(request, scene, opus):
    # Providers can outlive a settings change. Keep inference state request-local
    # so a short fragment cannot inherit another user's or game's instructions.
    if not request.text.strip() or not any(c.isalnum() for c in request.text):
        return opus(request.text)
    translated, _ = semantic.translate(
        request, scene, opus, Gate(), time.monotonic(), Pilot(kind(scene)), None
    )
    return translated
