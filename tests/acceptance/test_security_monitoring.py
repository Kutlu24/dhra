"""Security-event summary never echoes sensitive log material."""

from deploy.vm.check_security_logs import count_events


def test_security_monitor_counts_only_known_sanitized_events():
    lines = ['dhra | {"event":"login_failed"} secret-value\n',
             'dhra | {"event": "request_denied", "area": "auth", "status": 429}\n',
             'dhra | {"event": "other", "status": 403}\n']
    counts = count_events(lines)
    assert counts["login_failed"] == 1
    assert counts["request_denied"] == 1
    assert sum(counts.values()) == 2
