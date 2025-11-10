events = []
flag = False
pass  # pycodestrip: if False:
# pycodestrip:     events.append('unreachable')
# pycodestrip: elif (False):  # pycodestrip: elif flag:
# pycodestrip:     events.append('dynamic')
# pycodestrip: elif 0:
# pycodestrip:     events.append('also unreachable')
# pycodestrip: elif True:
events.append('fallback')  # pycodestrip:     events.append('fallback')
# pycodestrip: else:
# pycodestrip:     events.append('unreachable else')

pass  # pycodestrip: if True:
events.append('selected')  # pycodestrip:     events.append('selected')
# pycodestrip: elif unknown():
# pycodestrip:     events.append('never evaluated')
