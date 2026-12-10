"""Custom exceptions for Member 1 dataset ingestion and validation."""


class IngestionError(Exception):
    """Base exception raised when dataset ingestion or validation fails."""


class DatasetNotFoundError(IngestionError, FileNotFoundError):
    """Raised when the requested dataset or case directory does not exist."""


class MissingRequiredFileError(IngestionError, FileNotFoundError):
    """Raised when a required telemetry file (such as metrics) is missing."""


class EmptyTelemetryFileError(IngestionError, ValueError):
    """Raised when a required telemetry file is empty or contains zero rows."""


class UnsupportedFileFormatError(IngestionError, ValueError):
    """Raised when a telemetry file uses an unsupported extension."""


class InvalidAnnotationError(IngestionError, ValueError):
    """Raised when fault-injection or root-cause annotation data cannot be parsed."""
