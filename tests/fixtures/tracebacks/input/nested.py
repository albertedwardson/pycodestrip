import logging
from typing import cast


def inner():
    assert (
        True
    ), 'unexpected'
    logging.debug(
        'value: %s',
        123,
    )
    return cast(int, 1 / 0)


def outer():
    if True:
        return inner()


outer()
