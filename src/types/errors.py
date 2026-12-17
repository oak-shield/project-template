class ApplicationError(Exception):
    pass


class UnwrapError(Exception):
    """`unwrap()` on a Failure, or `unwrap_error()` on a Success: check the Result first."""
