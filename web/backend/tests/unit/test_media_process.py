"""Exercise cleanup without leaving a real stalled child behind."""
from subprocess import TimeoutExpired
from unittest.mock import Mock, call

import pytest

from app.jobs import media
from app.jobs.lifecycle import LostLease


@pytest.mark.parametrize("lost", [True, False], ids=["lost-lease", "time-limit"])
def test_interrupted_child_is_reaped(tmp_path, monkeypatch, lost):
    child = Mock()
    child.poll.return_value = None
    child.wait.side_effect = [TimeoutExpired("analyzer", 10), 0] if lost else [0]
    monkeypatch.setattr(media.subprocess, "Popen", Mock(return_value=child))
    heartbeat = Mock(side_effect=LostLease() if lost else None)
    with pytest.raises(LostLease if lost else TimeoutError):
        media.run_command(["analyzer"], "task", tmp_path / "attempt.log", heartbeat=heartbeat, timeout=-1)
    heartbeat.assert_called_once_with("task")
    child.terminate.assert_called_once_with()
    if lost:
        child.kill.assert_called_once_with()
        assert child.wait.call_args_list == [call(timeout=10), call()]
    else:
        child.kill.assert_not_called()
        child.wait.assert_called_once_with(timeout=10)


def test_failed_child_keeps_only_recent_log_in_exception(tmp_path, monkeypatch):
    child = Mock(returncode=1)
    child.poll.return_value = 1

    def launch(*args, stdout, **kwargs):
        stdout.write(b"begin" + b"x" * 8000 + b"end")
        stdout.flush()
        return child

    monkeypatch.setattr(media.subprocess, "Popen", launch)
    log = tmp_path / "attempt.log"
    with pytest.raises(RuntimeError, match="code 1") as exc:
        media.run_command(["analyzer"], "task", log, heartbeat=Mock(), timeout=20)
    assert "begin" not in str(exc.value) and str(exc.value).endswith("end")
    assert log.read_bytes().startswith(b"begin")
    child.terminate.assert_not_called()
