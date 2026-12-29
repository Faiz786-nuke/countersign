import socket

import pytest

from countersign import cli


def test_a_busy_port_is_explained_before_the_database_is_touched(monkeypatch: pytest.MonkeyPatch) -> None:
    upgraded: list[str] = []
    monkeypatch.setattr("countersign.db.migrate.upgrade", upgraded.append)
    with socket.create_server(("127.0.0.1", 0)) as other:
        port = other.getsockname()[1]
        monkeypatch.setattr("sys.argv", ["countersign", "serve", "--port", str(port)])
        with pytest.raises(SystemExit, match=f"Port {port} is already in use"):
            cli.main()
    assert upgraded == []
