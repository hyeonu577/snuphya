# Login failure grace period for healthcheck alerts

## Why

The day's first SNU login often fails the 2FA step ("Cannot find authcode") for a
while before it goes through. Each failed run sends `/fail`, and the next run's
login heartbeat sends a success ping, so healthchecks.io flips down/up and alerts
on every flip. On 2026-12-03 one bad morning produced four alerts (10:27 down,
10:28 up, 11:01 down, 11:04 up) for what was a normal, self-healing delay.

## Goal

Alert only when login has been failing for an hour. Shorter login failures stay
silent.

## Non-goals

- Fixing why the 2FA code is missed (separate issue).
- Changing how non-login errors are reported.
- Changing healthchecks.io settings (period, grace).

## Design

- Login failure = `cookie_manager.login_and_get_cookies()` exhausting its driver
  retries. It raises a dedicated `LoginError` (chained to the original
  exception, same message), so `main.py` can tell it apart from other errors.
- A small state file `login_failure.json` (gitignored) records when the current
  failure streak started (`first_failure_at`) and whether `/fail` was already
  sent for it (`alerted`). A successful login deletes it.
- When a run ends with `LoginError`:
  - streak younger than 60 minutes: send a **success** ping whose body says
    login has been failing for N minutes, and do not send `/fail`;
  - streak 60 minutes or older: send `/fail` as today and mark the streak
    alerted.
- While the streak is alerted, the login heartbeat does not send success pings,
  so the check stays down instead of flapping until a login succeeds.
- A `first_failure_at` from a previous calendar day starts a new streak; the Pi
  is off overnight and that gap must not count toward the hour.
- Every other error still sends `/fail` immediately. The existing
  `SNU server error` handling is unchanged.

## Approaches considered

- **Persisted failure streak (chosen).** Works across the 4-minute cron runs,
  keeps each run short, and the saved `alerted` flag is what stops the
  post-alert flapping.
- **Retry inside one run for an hour.** Holds the lock for an hour, needs the
  30-minute heartbeat cap (which catches hung runs) raised, and still flaps
  after the hour without saved state. Rejected.
- **Raise the healthchecks.io grace to an hour and stop failing on login
  errors.** Delays every other alert (including a dead Pi) by an hour.
  Rejected.

## Left to the implementer

- Exact file location (next to `cookies.json`) and JSON shape.
- Treat an unreadable or corrupt state file as "no streak".
