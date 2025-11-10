import logging
from typing import cast


def inner():
    # pycodestrip:     assert (
  # pycodestrip:         True
  # pycodestrip:     ), 'unexpected'
    # pycodestrip:     logging.debug(
  # pycodestrip:         'value: %s',
  # pycodestrip:         123,
  # pycodestrip:     )
    return (1 / 0)  # pycodestrip:     return cast(int, 1 / 0)


def outer():
    pass  # pycodestrip:     if True:
    return inner()  # pycodestrip:         return inner()


outer()
