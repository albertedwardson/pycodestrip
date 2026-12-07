events = []
flag = False
if False:
    events.append('unreachable')
elif flag:
    events.append('dynamic')
elif 0:
    events.append('also unreachable')
elif True:
    events.append('fallback')
else:
    events.append('unreachable else')

if True:
    events.append('selected')
elif unknown():
    events.append('never evaluated')
