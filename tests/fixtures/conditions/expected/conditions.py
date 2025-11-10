events = []
pass  # pycodestrip: if True:
events.append('true')  # pycodestrip:     events.append('true')
# pycodestrip: else:
# pycodestrip:     events.append('dead')
pass  # pycodestrip: if False:
# pycodestrip:     events.append('dead')
# pycodestrip: else:
events.append('false')  # pycodestrip:     events.append('false')
pass  # pycodestrip: if not 0:
events.append('not zero')  # pycodestrip:     events.append('not zero')
pass  # pycodestrip: if False: events.append('dead')
events.append('inline')  # pycodestrip: if True: events.append('inline')
pass  # pycodestrip: if False:
# pycodestrip:     assigned = 1
# pycodestrip: elif True:
events.append('elif stays')  # pycodestrip:     events.append('elif stays')
