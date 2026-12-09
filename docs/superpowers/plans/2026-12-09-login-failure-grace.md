# Login Failure Grace Period Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Send the healthcheck `/fail` ping for login failures only once login has been failing for 60 minutes, and stop the post-alert up/down flapping.

**Architecture:** A new `login_failure.py` keeps a persisted failure streak in `login_failure.json`. `cookie_manager` raises `LoginError` when login gives up, clears the streak when login succeeds, and skips the login heartbeat while the streak is alerted. `main.py` moves its generic failure branch into `report_failure()`, which records the streak and sends either a success ping with a note or `/fail`.

**Tech Stack:** Python 3 (`/home/pi/python/.venv/bin/python`), stdlib `unittest` + `unittest.mock` (pytest is not installed).

**Spec:** `docs/superpowers/specs/2026-12-09-login-failure-grace-design.md`

## Global Constraints

- Alert threshold: `LOGIN_FAILURE_ALERT_MINUTES = 60`.
- State file: `LOGIN_FAILURE_FILE = f'{CURRENT_PATH}login_failure.json'`, gitignored.
- A streak whose `first_failure_at` is on an earlier calendar day than `now` counts as no streak.
- Non-login errors keep sending `/fail` immediately; the `'SNU server error' in str(e)` branch in `main.py` stays as it is.
- Every file in this repo is CRLF. After each edit run
  `/home/pi/python/.venv/bin/python -c "import sys; [open(p,'wb').write(open(p,'rb').read().replace(b'\r\n',b'\n').replace(b'\n',b'\r\n')) for p in sys.argv[1:]]" <files>`
  and confirm `git diff --stat` only counts the lines you meant to change.
- Test command (from the repo root): `/home/pi/python/.venv/bin/python -m unittest discover -s tests -v`

## Review Focus

1. A login that fails with `SNU server error` is wrapped in `LoginError`; `str(e)` must still contain `SNU server error` so `main.py` keeps its existing branch (Task 2 test).
2. An empty or corrupt `login_failure.json` must count as no streak, never crash the run (Task 1 test).
3. An alerted streak left over from yesterday must not suppress the next morning's heartbeat or alert at once (Task 1 tests).
4. A non-login error during an active streak sends `/fail` immediately and does not touch the streak (Task 3 test).
5. A successful login after an alert clears the streak, so the next failure starts a fresh hour (Task 2 test).

---

### Task 1: Failure streak store

**Files:**
- Create: `login_failure.py`
- Modify: `config.py` (add the two constants next to `COOKIE_FILE` / `MAX_*`)
- Modify: `.gitignore` (add `login_failure.json`)
- Modify: `README.md` (one line in Structure: `login_failure.py  Login failure streak for healthcheck alerting`)
- Test: `tests/test_login_failure.py`

**Interfaces:**
- Produces, in `login_failure.py` (reads `LOGIN_FAILURE_FILE` and `LOGIN_FAILURE_ALERT_MINUTES` as module globals so tests can patch them):
  - `class FailureStatus(NamedTuple): minutes: int; alert: bool`
  - `record_failure(started_at: datetime.datetime, now: datetime.datetime) -> FailureStatus`: if there is no current streak (missing, corrupt, or from an earlier day than `now`), start one at `started_at`. `minutes = int((now - first_failure_at).total_seconds() // 60)`, `alert = minutes >= LOGIN_FAILURE_ALERT_MINUTES`. Once `alerted` is true, it stays true for the streak. Saves `{"first_failure_at": iso, "alerted": bool}`.
  - `is_alerted(now: datetime.datetime) -> bool`: true only for a current (same-day) streak with `alerted` true.
  - `clear() -> None`: removes the file. Missing is fine.

- [ ] **Step 1: Write the failing tests** in `tests/test_login_failure.py`. Each test patches `login_failure.LOGIN_FAILURE_FILE` to a path in a `tempfile.TemporaryDirectory()`. Use `T = datetime.datetime(2026, 12, 9, 10, 0)`.
  - `test_first_failure_starts_streak`: `record_failure(T, T + 13min)` → `FailureStatus(13, False)`; file exists.
  - `test_streak_counts_from_first_run_start`: `record_failure(T, T+13min)`, then `record_failure(T+28min, T+59min)` → `minutes == 59`, `alert is False`.
  - `test_alerts_at_sixty_minutes`: then `record_failure(T+60min, T+60min)` → `alert is True`; `is_alerted(T+61min) is True`.
  - `test_alert_is_sticky`: after an alert, patch `LOGIN_FAILURE_ALERT_MINUTES` to 1000 and record again → `alert is True`.
  - `test_previous_day_streak_restarts`: alerted streak starting at `T - 1 day`; `is_alerted(T) is False`; `record_failure(T, T+5min)` → `FailureStatus(5, False)`.
  - `test_corrupt_file_is_no_streak`: write `b''`, then separately `b'{not json'` → `is_alerted(T) is False` and `record_failure(T, T+1min) == FailureStatus(1, False)`.
  - `test_clear_removes_streak`: after an alert, `clear()` → `is_alerted(T+61min) is False`; `clear()` again does not raise.

- [ ] **Step 2: Run the tests to verify they fail**
  Expected: `ModuleNotFoundError: No module named 'login_failure'`.

- [ ] **Step 3: Implement `login_failure.py`, the `config.py` constants, and the `.gitignore` and `README.md` lines.** Use `json` and `datetime.fromisoformat`; catch `OSError`, `ValueError`, `KeyError`, `TypeError` on read and treat them as no streak. Write new files as CRLF.

- [ ] **Step 4: Run the tests to verify they pass**
  Expected: 7 tests, `OK`.

- [ ] **Step 5: Commit**
  `git add login_failure.py config.py .gitignore README.md tests/test_login_failure.py && git commit -m "Add persisted login failure streak"`

### Task 2: LoginError, streak clear, heartbeat suppression

**Files:**
- Modify: `cookie_manager.py` (`login_and_get_cookies`, new exception class next to `SessionExpiredError`)
- Test: `tests/test_cookie_manager.py`

**Interfaces:**
- Consumes: `login_failure.clear()`, `login_failure.is_alerted(now)` (Task 1).
- Produces: `class LoginError(Exception)` in `cookie_manager`. `login_and_get_cookies()` raises `LoginError(str(last_exc)) from last_exc` after `MAX_DRIVER_RETRIES` failed attempts, calls `login_failure.clear()` right after `save_cookies` succeeds, and enters `healthcheck.heartbeat(...)` only when `is_first_login_of_day() and not login_failure.is_alerted(datetime.datetime.now())`.

- [ ] **Step 1: Write the failing tests** in `tests/test_cookie_manager.py`. Patch `cookie_manager.scraper.get_driver` (returns a `MagicMock` driver), `cookie_manager.snulogin.snu_login`, `cookie_manager.save_cookies`, `cookie_manager.healthcheck.heartbeat` (a `MagicMock` usable as a context manager), `cookie_manager.is_first_login_of_day`, `cookie_manager.login_failure.clear` and `cookie_manager.login_failure.is_alerted`.
  - `test_raises_login_error_after_retries`: `snu_login` raises `Exception('Cannot find authcode')` every time → `assertRaises(cookie_manager.LoginError)`; `get_driver.call_count == 3`; `clear` not called.
  - `test_login_error_keeps_snu_server_error_text`: `snu_login` raises `Exception('SNU server error')` → `'SNU server error' in str(err)`.
  - `test_success_clears_streak`: `snu_login` succeeds, `driver.get_cookies()` returns `[{'name': 'a', 'value': 'b'}]` → returns `{'a': 'b'}`; `clear` called once.
  - `test_heartbeat_skipped_when_alerted`: first login of day, `is_alerted` True → `heartbeat` not called.
  - `test_heartbeat_used_when_not_alerted`: first login of day, `is_alerted` False → `heartbeat` called once.

- [ ] **Step 2: Run the tests to verify they fail**
  Expected: `AttributeError` on `cookie_manager.LoginError` / `cookie_manager.login_failure`.

- [ ] **Step 3: Implement the changes in `cookie_manager.py`.** Keep the retry loop's shape. Only the final attempt's exception is wrapped, and the trailing `RuntimeError` stays unreachable as it is today.

- [ ] **Step 4: Run the full test suite to verify it passes**
  Expected: 12 tests, `OK`.

- [ ] **Step 5: Commit**
  `git add cookie_manager.py tests/test_cookie_manager.py && git commit -m "Raise LoginError and skip heartbeat once a login outage is alerted"`

### Task 3: Grace period in main's failure reporting

**Files:**
- Modify: `main.py` (new `report_failure`, `run_started_at` captured at the top of the `__main__` try, the `else` branch replaced by `report_failure(e, run_started_at)`)
- Test: `tests/test_main_report_failure.py`

**Interfaces:**
- Consumes: `cookie_manager.LoginError` (Task 2). `login_failure.record_failure(started_at, now) -> FailureStatus` (Task 1).
- Produces: `report_failure(e: Exception, run_started_at: datetime.datetime) -> None` in `main.py`.
  - For `LoginError`: `status = login_failure.record_failure(run_started_at, datetime.datetime.now())`.
    - If `status.alert`, send `healthcheck.ping_fail(error_message)`.
    - Otherwise send `healthcheck.ping_success(f'login failing for {status.minutes} min, alerting at {LOGIN_FAILURE_ALERT_MINUTES} min\n\n{e}\n\n' + "\n".join(log_collector.flush_lines()))` and log the same first line with `logger.warning`.
  - Any other exception: `healthcheck.ping_fail(error_message)`, with no call to `record_failure`.
  - `error_message` is the existing `f'에러 발생함\n{datetime.datetime.now()}\n\n{e}\n\n{traceback.format_exc()}'`.

- [ ] **Step 1: Write the failing tests** in `tests/test_main_report_failure.py`. Patch `main.healthcheck.ping_fail`, `main.healthcheck.ping_success` and `main.login_failure.record_failure`.
  - `test_login_failure_within_hour_pings_success`: `record_failure` returns `FailureStatus(13, False)`. `report_failure(cookie_manager.LoginError('Cannot find authcode'), T)` → `ping_success` called once with a body starting `'login failing for 13 min, alerting at 60 min'` and containing `'Cannot find authcode'`; `ping_fail` not called.
  - `test_login_failure_after_hour_pings_fail`: `FailureStatus(61, True)` → `ping_fail` called once, `ping_success` not called.
  - `test_other_error_pings_fail_without_streak`: `report_failure(RuntimeError('boom'), T)` → `ping_fail` called once; `record_failure` not called.

- [ ] **Step 2: Run the tests to verify they fail**
  Expected: `AttributeError: module 'main' has no attribute 'report_failure'`.

- [ ] **Step 3: Implement `report_failure` and wire it into the `__main__` block.**

- [ ] **Step 4: Run the full test suite to verify it passes**
  Expected: 15 tests, `OK`. Also run `/home/pi/python/.venv/bin/python -m py_compile *.py`.

- [ ] **Step 5: Commit**
  `git add main.py tests/test_main_report_failure.py && git commit -m "Hold login failure alerts until login has failed for an hour"`
