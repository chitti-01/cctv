from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse


class AppError(Exception):
    def __init__(self, detail: str, status_code: int = 400, code: str = "app_error"):
        self.detail = detail
        self.status_code = status_code
        self.code = code
        super().__init__(detail)


class NotFoundError(AppError):
    def __init__(self, detail: str = "Resource not found.", code: str = "not_found"):
        super().__init__(detail=detail, status_code=404, code=code)


class ForbiddenError(AppError):
    def __init__(self, detail: str = "You do not have permission to perform this action.", code: str = "forbidden"):
        super().__init__(detail=detail, status_code=403, code=code)


class UnauthorizedError(AppError):
    def __init__(self, detail: str = "Authentication required.", code: str = "unauthorized"):
        super().__init__(detail=detail, status_code=401, code=code)


class ValidationError(AppError):
    def __init__(self, detail: str = "Invalid request data.", code: str = "validation_error"):
        super().__init__(detail=detail, status_code=400, code=code)


class ConflictError(AppError):
    def __init__(self, detail: str = "Resource conflict.", code: str = "conflict"):
        super().__init__(detail=detail, status_code=409, code=code)


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def handle_app_error(_request: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.detail, "code": exc.code},
        )
