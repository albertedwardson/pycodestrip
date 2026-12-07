def f():
    pass  # pycodestrip:     assert False, 'message'

pass  # pycodestrip: if True: pass  # pycodestrip: if True: assert 1
