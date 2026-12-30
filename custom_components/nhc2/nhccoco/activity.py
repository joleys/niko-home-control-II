"""Remembers what recently happened on the connection, for the diagnostics download.

This module has no Home Assistant dependency. The MQTT threads write to it while Home
Assistant reads it, hence the lock.
"""
from collections import deque
from datetime import datetime, timezone
import threading

# Metering devices report every few seconds, so events need more room than commands
MAX_EVENTS = 100
MAX_COMMANDS = 50


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec='milliseconds')


class ActivityLog:
    """The state of the connection, and the last events and commands."""

    def __init__(self):
        self._lock = threading.Lock()
        self._connected = False
        self._connected_since = None
        self._connections = 0
        self._last_disconnect = None
        self._last_message = None
        self._events = deque(maxlen=MAX_EVENTS)
        self._commands = deque(maxlen=MAX_COMMANDS)

    def connected(self) -> None:
        with self._lock:
            self._connected = True
            self._connected_since = _now()
            self._connections += 1

    def disconnected(self) -> None:
        """Also called for every refused reconnect: only the first call is the loss itself."""
        with self._lock:
            if self._connected:
                self._last_disconnect = _now()
            self._connected = False

    def message_received(self) -> None:
        with self._lock:
            self._last_message = _now()

    def event(self, message: dict) -> None:
        with self._lock:
            self._events.append({'time': _now(), 'message': message})

    def command(self, message: dict) -> None:
        with self._lock:
            self._commands.append({'time': _now(), 'message': message})

    def connection(self) -> dict:
        with self._lock:
            return {
                'connected': self._connected,
                'connected_since': self._connected_since if self._connected else None,
                'reconnects': max(self._connections - 1, 0),
                'last_disconnect': self._last_disconnect,
                'last_message_received': self._last_message,
            }

    def recent(self) -> tuple[list, list]:
        """The last events and commands, oldest first."""
        with self._lock:
            return list(self._events), list(self._commands)
