class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status = status
        self.code = code


class NotFound(ApiError):
    def __init__(self, resource: str):
        super().__init__(404, "not_found", f"Объект не найден ({resource})")


class Conflict(ApiError):
    def __init__(self, message: str):
        super().__init__(409, "conflict", message)


class Unauthorized(ApiError):
    def __init__(self):
        super().__init__(401, "unauthorized", "Неверные учётные данные или токен")


class Forbidden(ApiError):
    def __init__(self):
        super().__init__(403, "forbidden", "Требуются права администратора")


class IntegrationError(ApiError):
    def __init__(self, provider: str):
        super().__init__(502, "integration_error", f"Сервис недоступен ({provider})")
