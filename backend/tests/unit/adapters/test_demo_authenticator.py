"""Demo sign-in: a name from a fixed list, no password."""

import pytest

from app.adapters.outbound.auth.demo_authenticator import DemoAuthenticator
from app.core.domain.errors import NotAuthenticated


def test_demo_user_on_the_list_is_accepted():
    assert DemoAuthenticator(["ali", "ayse"]).authenticate("Demo ayse") == "ayse"


@pytest.mark.parametrize("header", [None, "", "Demo", "Demo mallory", "Bearer ali", "ali"])
def test_anything_else_is_refused(header):
    with pytest.raises(NotAuthenticated):
        DemoAuthenticator(["ali", "ayse"]).authenticate(header)
