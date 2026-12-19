class ServiceError(Exception):
    """Yagona xato formati: {"error": {"code", "message"}} (spetsifikatsiya 8.6)."""

    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
