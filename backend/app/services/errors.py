class DatasetNotFoundError(Exception):
    pass


class DatasetValidationError(Exception):
    pass


class DatasetFileError(Exception):
    pass


class UploadTooLargeError(Exception):
    pass


class WorksheetSelectionRequired(Exception):
    def __init__(self, sheets: list[str]):
        super().__init__("Workbook contains multiple worksheets. Select one with sheet_name.")
        self.sheets = sheets


class StorageQuotaError(Exception):
    """The user or application has reached a storage/run quota."""


class RunQueueFullError(Exception):
    """The pipeline run queue is at capacity."""
