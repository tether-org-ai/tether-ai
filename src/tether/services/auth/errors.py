"""What can go wrong in authentication. The API turns these into problem+json; services never import the API."""


class AuthError(Exception):
    pass


class AlreadySetUp(AuthError):
    """The admin account exists, so setup is over for good."""


class SetupCodeInvalid(AuthError):
    """The one-time setup code is missing, wrong, or already used."""


class UnattendedSetupError(AuthError):
    """TETHER_ADMIN_USERNAME / TETHER_ADMIN_PASSWORD_FILE are set but cannot create the admin."""


class InvalidCredentials(AuthError):
    """Wrong username or wrong password. One error for both, so the answer cannot tell them apart."""


class TooManyAttempts(AuthError):
    """Too many failed sign-ins: try again after `retry_after` seconds."""

    def __init__(self, retry_after: float) -> None:
        super().__init__(f"try again in {retry_after:.0f} seconds")
        self.retry_after = retry_after


class NoAdmin(AuthError):
    """There is no admin account yet: nothing to show or reset."""
