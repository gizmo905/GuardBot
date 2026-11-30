from importlib.metadata import version

import guardbot


def test_guardbot_package_is_installed():
    assert guardbot.__name__ == "guardbot"
    assert version("guardbot")
