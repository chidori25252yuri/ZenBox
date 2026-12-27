import os
import sys
import logging
import threading
import traceback
import faulthandler
from logging.handlers import RotatingFileHandler
from PyQt6.QtCore import qInstallMessageHandler, QtMsgType

from config import APP_DIR

LOG_DIR = os.path.join(APP_DIR, "logs")
LOG_FILE = os.path.join(LOG_DIR, "zenmodhub.log")
CRASH_FILE = os.path.join(LOG_DIR, "crash_native.log")

_CRASH_FH = None
_LOGGER = None


def setup_logging():
    global _LOGGER, _CRASH_FH
    if _LOGGER is not None:
        return _LOGGER

    os.makedirs(LOG_DIR, exist_ok=True)
    logger = logging.getLogger("ZenModHub")
    logger.setLevel(logging.INFO)
    logger.handlers.clear()

    fmt = logging.Formatter("%(asctime)s [%(levelname)s] [%(threadName)s] %(message)s", "%Y-%m-%d %H:%M:%S")
    fh = RotatingFileHandler(LOG_FILE, maxBytes=2 * 1024 * 1024, backupCount=3, encoding="utf-8")
    fh.setFormatter(fmt)
    logger.addHandler(fh)

    # Enable native C/C++ segfault faulthandler dump
    try:
        _CRASH_FH = open(CRASH_FILE, "a", encoding="utf-8")
        faulthandler.enable(file=_CRASH_FH, all_threads=True)
    except Exception:
        pass

    # Global Python exception hook
    def _sys_excepthook(exc_type, exc_value, exc_tb):
        tb_str = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
        logger.critical("Uncaught exception:\n%s", tb_str)

    sys.excepthook = _sys_excepthook

    # Global background thread exception hook
    def _thread_excepthook(args):
        tb_str = "".join(traceback.format_exception(args.exc_type, args.exc_value, args.exc_traceback))
        logger.critical("Uncaught thread exception (%s):\n%s", args.thread.name if args.thread else "?", tb_str)

    threading.excepthook = _thread_excepthook

    # Qt internal message handler
    def _qt_msg_handler(mode, ctx, msg):
        if mode == QtMsgType.QtWarningMsg:
            logger.warning("[Qt] %s", msg)
        elif mode == QtMsgType.QtCriticalMsg:
            logger.error("[Qt] %s", msg)
        elif mode == QtMsgType.QtFatalMsg:
            logger.critical("[Qt FATAL] %s", msg)

    qInstallMessageHandler(_qt_msg_handler)

    _LOGGER = logger
    logger.info("================ ZenMod Hub Started ================")
    return logger


def get_logger():
    return setup_logging()
