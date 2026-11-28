"""Exception hierarchy for SUCI concealment and de-concealment."""


class SuciError(Exception):
    """Base class for all errors raised by the suci5g package."""


class EncodingError(SuciError):
    """Raised for malformed SUPI, MSIN, BCD, SUCI or NAS encodings."""


class KeyMaterialError(SuciError):
    """Raised for invalid, unsupported or missing key material."""


class UnsupportedSchemeError(SuciError):
    """Raised when a protection scheme identifier is not registered."""


class DeconcealmentError(SuciError):
    """Raised when SUCI de-concealment fails.

    The public message is intentionally uniform so that callers exposing it
    to a peer do not create a distinguishing oracle. The ``reason`` attribute
    carries an internal diagnostic code for testing and local logging only.
    """

    def __init__(self, reason: str):
        super().__init__("SUCI de-concealment failed")
        self.reason = reason
