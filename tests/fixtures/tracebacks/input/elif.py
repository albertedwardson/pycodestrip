flag = False
if False:
    raise RuntimeError('dead')
elif flag:
    raise RuntimeError('dynamic')
elif True:
    raise ValueError('live')
