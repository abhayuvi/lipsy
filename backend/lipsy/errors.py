"""Exception hierarchy. ``UserError`` messages are safe to show in the UI."""


class LipsyError(Exception):
    """Base class for all application errors."""


class UserError(LipsyError):
    """The input or configuration breaks a documented requirement."""


class MediaError(LipsyError):
    """ffmpeg or ffprobe failed."""
