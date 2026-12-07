def compute():
    # pycodestrip:     LIMIT = 2000
    # pycodestrip:     ENABLED = False
    pass  # pycodestrip:     if (False):  # pycodestrip:     if ENABLED:
    # pycodestrip:         return 0
    return (2000) + 5  # pycodestrip:     return LIMIT + 5


def reassigned():
    LIMIT = 2000
    LIMIT = 3
    return LIMIT + 5


def identity():
    TOKEN = 'a long constant value'
    return TOKEN is TOKEN


def dynamic():
    LIMIT = 2000
    exec('LIMIT = 3')
    return LIMIT + 5
