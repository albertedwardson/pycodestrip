events = []
if True:
    events.append('true')
else:
    events.append('dead')
if False:
    events.append('dead')
else:
    events.append('false')
if not 0:
    events.append('not zero')
if False: events.append('dead')
if True: events.append('inline')
if False:
    assigned = 1
elif True:
    events.append('elif stays')
