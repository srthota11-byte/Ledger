"""Conservative training-format framing removal; never reads labels or gold spans."""

import re

PREFIX = re.compile(r"^(SQ\s+\*|TST-|PAYPAL\s+\*)\s*(.+)$", re.I)
MARKED = re.compile(r"^(.+?)\s+#\d{3,6}\s+(CA|NY|TX|ONLINE)$", re.I)


def preprocess(text):
    match = PREFIX.fullmatch(text)
    if not match:
        return text
    marker, core = match.groups()
    if PREFIX.match(core) or not core.strip() or "|" in core or "\n" in core:
        return text
    if marker.upper().startswith(("SQ", "TST")):
        tail = MARKED.fullmatch(core)
        if not tail or not tail[1].strip() or "#" in tail[1]:
            return text
        core = tail[1]
    # Unmarked PAYPAL numeric/state suffixes could be useful merchant information.
    return core.strip()


class PreprocessedEncoder:
    def __init__(self, encoder):
        self.encoder = encoder

    def encode(self, texts, batch_size=32):
        return self.encoder.encode([preprocess(t) for t in texts], batch_size=batch_size)
