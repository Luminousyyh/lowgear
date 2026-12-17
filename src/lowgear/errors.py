"""Exceptions that are safe to show to a person using the CLI."""


class LowgearError(Exception):
    """Base class for expected, user-facing failures."""


class ActionError(LowgearError):
    """The model returned something that is not a valid Lowgear action."""


class ProviderError(LowgearError):
    """The model provider could not produce a plan."""


class BackendError(LowgearError):
    """The desktop backend could not observe or act."""


class TraceError(LowgearError):
    """A run trace is missing or malformed."""


class VoiceError(LowgearError):
    """The microphone or speech-to-text endpoint could not produce a goal."""
