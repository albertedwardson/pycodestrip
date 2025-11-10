def calculate():
    # pycodestrip:     LIMIT = 2000
    # pycodestrip:     ENABLED = False
    pass  # pycodestrip:     if (False):  # pycodestrip:     if ENABLED:
    # pycodestrip:         return 0
    return (2000) // 0  # pycodestrip:     return LIMIT // 0


calculate()
