"""Persisted login failure streak, so short 2FA outages do not alert.

A streak starts at the first run whose login gave up and ends when a login or
a whole run succeeds. Each cron run is its own process, so the streak lives in
a file.
"""
import datetime
import json
import logging
import os
import tempfile
from typing import NamedTuple

from config import LOGIN_FAILURE_ALERT_MINUTES, LOGIN_FAILURE_FILE

logger = logging.getLogger('snuphya')


class FailureStatus(NamedTuple):
    minutes: int
    alert: bool


def _load(now):
    """Return (first_failure_at, alerted) for a streak from today, else None."""
    try:
        with open(LOGIN_FAILURE_FILE, 'r', encoding='utf-8') as f:
            data = json.load(f)
        first_failure_at = datetime.datetime.fromisoformat(data['first_failure_at'])
        alerted = data['alerted']
    except (OSError, ValueError, KeyError, TypeError):
        return None
    # Only _save writes this file; anything else counts as no streak.
    if first_failure_at.tzinfo is not None or not isinstance(alerted, bool):
        return None
    # The Pi is off overnight; that gap must not count toward the alert.
    if first_failure_at.date() != now.date():
        return None
    return first_failure_at, alerted


def _save(first_failure_at, alerted):
    # Write a temp file and rename it over the old one, so a power cut
    # mid-write cannot leave a truncated file that silently restarts the streak.
    directory = os.path.dirname(LOGIN_FAILURE_FILE) or '.'
    prefix = os.path.basename(LOGIN_FAILURE_FILE) + '.'
    fd, tmp_path = tempfile.mkstemp(dir=directory, prefix=prefix, suffix='.tmp')
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            json.dump({'first_failure_at': first_failure_at.isoformat(), 'alerted': alerted}, f)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_path, LOGIN_FAILURE_FILE)
    except BaseException:
        try:
            os.remove(tmp_path)
        except OSError:
            pass
        raise


def record_failure(started_at, now):
    streak = _load(now)
    if streak is None:
        first_failure_at, alerted = started_at, False
    else:
        first_failure_at, alerted = streak
    elapsed = int((now - first_failure_at).total_seconds() // 60)
    alerted = alerted or elapsed >= LOGIN_FAILURE_ALERT_MINUTES
    _save(first_failure_at, alerted)
    return FailureStatus(elapsed, alerted)


def is_alerted(now):
    streak = _load(now)
    return streak is not None and streak[1]


def clear():
    try:
        os.remove(LOGIN_FAILURE_FILE)
    except FileNotFoundError:
        pass
    except OSError as e:
        logger.warning(f'could not clear login failure streak: {e}')
