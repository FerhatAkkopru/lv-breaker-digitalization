"""Port: tells who is making a request.

The demo adapter accepts a name from a fixed list; a company SSO or "Sign in with Apple"
adapter would check a token instead. The rest of the system only ever sees the user's name.
"""

from typing import Protocol


class Authenticator(Protocol):
    def authenticate(self, authorization: str | None) -> str:
        """Return the user's name for the Authorization header value, or raise NotAuthenticated."""
        ...
