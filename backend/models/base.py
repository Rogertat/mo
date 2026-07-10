from datetime import datetime, timezone
import warnings

warnings.filterwarnings("ignore", message="error reading bcrypt version")


def utc_now():
    return datetime.now(timezone.utc)
