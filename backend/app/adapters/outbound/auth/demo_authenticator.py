"""Authenticator for the demo: "Authorization: Demo <name>", where the name must be on a fixed list.

There is no password. It exists so the screens can show who approved what, and so two browsers
can act as two people (Ali and Ayse) to show what happens when they edit the same order.
It must be replaced by a real sign-in (company SSO, Sign in with Apple, ...) before real use.
"""

from app.core.domain.errors import NotAuthenticated


class DemoAuthenticator:
    def __init__(self, users: list[str]):
        self._users = {name.casefold(): name for name in users}  # "Ali", "ALI" and "ali" are the same person

    def authenticate(self, authorization: str | None) -> str:
        scheme, _, name = (authorization or "").partition(" ")
        if scheme != "Demo" or not name.strip():
            raise NotAuthenticated("send 'Authorization: Demo <name>'")
        user = self._users.get(name.strip().casefold())
        if user is None:
            raise NotAuthenticated(f"{name!r} is not a demo user")
        return user  # always the name as written in the list, so records stay consistent
