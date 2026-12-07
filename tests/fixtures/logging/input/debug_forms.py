import logging as log
from logging import DEBUG as debug_level, getLogger, log as emit

logger = getLogger("app")
logger.log(debug_level, "debug")
logger.log(10, "debug")
emit(log.DEBUG, "debug")
log.getLogger("app").debug("debug")
log.getLogger("app").log(log.DEBUG, "debug")
logger.log(log.INFO, "keep")

if logger.isEnabledFor(log.DEBUG):
    logger.debug("debug")
    logger.log(debug_level, "debug too")

if logger.isEnabledFor(log.DEBUG):
    logger.debug("debug")
    print("keep")

if logger.isEnabledFor(log.DEBUG):
    logger.debug("debug")
else:
    print("keep else")
