def run():
    # pycodestrip:     assert (
  # pycodestrip:         False
  # pycodestrip:     ), 'broken'
    raise ValueError('production failure')
run()
