from typing import cast as c
result = ((1 + 2)) * 3  # pycodestrip: result = c(int, c(int, 1 + 2)) * 3
