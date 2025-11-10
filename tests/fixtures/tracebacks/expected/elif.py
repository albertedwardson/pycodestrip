flag = False
pass  # pycodestrip: if False:
# pycodestrip:     raise RuntimeError('dead')
# pycodestrip: elif (False):  # pycodestrip: elif flag:
# pycodestrip:     raise RuntimeError('dynamic')
# pycodestrip: elif True:
raise ValueError('live')  # pycodestrip:     raise ValueError('live')
