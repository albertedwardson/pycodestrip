import logging as log
from logging import DEBUG as debug_level, getLogger, log as emit

logger = getLogger("app")
# pycodestrip: logger.log(debug_level, "debug")
# pycodestrip: logger.log(10, "debug")
# pycodestrip: emit(log.DEBUG, "debug")
# pycodestrip: log.getLogger("app").debug("debug")
# pycodestrip: log.getLogger("app").log(log.DEBUG, "debug")
logger.log(log.INFO, "keep")

# pycodestrip: if logger.isEnabledFor(log.DEBUG):
  # pycodestrip:     logger.debug("debug")
  # pycodestrip:     logger.log(debug_level, "debug too")

if logger.isEnabledFor(log.DEBUG):
    # pycodestrip:     logger.debug("debug")
    print("keep")

if logger.isEnabledFor(log.DEBUG):
    pass  # pycodestrip:     logger.debug("debug")
else:
    print("keep else")
