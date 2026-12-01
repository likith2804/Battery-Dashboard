import logging
import os
from logging.handlers import RotatingFileHandler


def setup_logger():
    os.makedirs("logs", exist_ok=True)
    logger = logging.getLogger("battery_dashboard")
    logger.setLevel(logging.INFO)
    if logger.handlers:  # avoid duplicate handlers on Flask's reloader
        return logger

    fmt = logging.Formatter("%(asctime)s | %(levelname)-8s | %(name)s | %(message)s")

    file_handler = RotatingFileHandler("logs/dashboard.log", maxBytes=2_000_000, backupCount=5)
    file_handler.setFormatter(fmt)
    console_handler = logging.StreamHandler()
    console_handler.setFormatter(fmt)

    logger.addHandler(file_handler)
    logger.addHandler(console_handler)
    return logger
