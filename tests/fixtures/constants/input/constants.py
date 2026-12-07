def compute():
    LIMIT = 2000
    ENABLED = False
    if ENABLED:
        return 0
    return LIMIT + 5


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
