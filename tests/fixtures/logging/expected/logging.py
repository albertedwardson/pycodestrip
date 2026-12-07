import logging as log
from logging import debug as dbg
# pycodestrip: log.debug('one')
# pycodestrip: dbg('two')
# pycodestrip: logger.debug('three')
logger.info('keep')
value = logger.debug('keep expression')
