"""Test-only tripwire: counts and refuses socket and subprocess creation inside this process.

It is a Python-level control used to show that the validator makes no such attempt. It is not an
operating-system sandbox, and it does not stop native code or other processes.
"""
import os
import socket
import subprocess


class GuardViolation(RuntimeError):
    pass


class NoNetworkNoSubprocess:
    def __init__(self):
        self.socket_attempts = 0
        self.subprocess_attempts = 0

    def __enter__(self):
        self._saved = (socket.socket, socket.create_connection, subprocess.Popen, os.system, os.popen)
        guard = self

        class _Socket(socket.socket):
            def __init__(self, *a, **k):
                guard.socket_attempts += 1
                raise GuardViolation("socket refused")

        def _create(*a, **k):
            guard.socket_attempts += 1
            raise GuardViolation("socket refused")

        class _Popen:
            def __init__(self, *a, **k):
                guard.subprocess_attempts += 1
                raise GuardViolation("subprocess refused")

        def _system(*a, **k):
            guard.subprocess_attempts += 1
            raise GuardViolation("subprocess refused")

        socket.socket, socket.create_connection, subprocess.Popen = _Socket, _create, _Popen
        os.system, os.popen = _system, _system
        return self

    def __exit__(self, *exc):
        socket.socket, socket.create_connection, subprocess.Popen, os.system, os.popen = self._saved
        return False
