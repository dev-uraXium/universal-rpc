"""Minimal Discord RPC client over the local named pipe (no pypresence needed)."""
import json
import os
import struct
import uuid

OP_HANDSHAKE, OP_FRAME, OP_CLOSE = 0, 1, 2


class DiscordIPC:
    def __init__(self, client_id):
        self.client_id = str(client_id)
        self.pipe = None
        self.supports_status_display = True

    @property
    def connected(self):
        return self.pipe is not None

    def connect(self):
        last = None
        for i in range(10):
            try:
                self.pipe = open(rf"\\?\pipe\discord-ipc-{i}", "w+b", buffering=0)
                break
            except OSError as e:
                last = e
        if not self.pipe:
            raise ConnectionError(f"Discord isn't running ({last})")
        self._send(OP_HANDSHAKE, {"v": 1, "client_id": self.client_id})
        op, data = self._recv()
        if op == OP_CLOSE or data.get("evt") != "READY":
            self.close()
            raise ConnectionError(f"Handshake rejected: {data.get('message', data)}  (check client_id)")
        return data.get("data", {}).get("user", {})

    def close(self):
        if self.pipe:
            try:
                self._send(OP_CLOSE, {})
            except Exception:
                pass
            try:
                self.pipe.close()
            except Exception:
                pass
        self.pipe = None

    def _send(self, op, payload):
        body = json.dumps(payload, separators=(",", ":")).encode()
        self.pipe.write(struct.pack("<II", op, len(body)) + body)

    def _read_exact(self, n):
        buf = b""
        while len(buf) < n:
            chunk = self.pipe.read(n - len(buf))
            if not chunk:
                raise ConnectionError("pipe closed")
            buf += chunk
        return buf

    def _recv(self):
        op, length = struct.unpack("<II", self._read_exact(8))
        return op, json.loads(self._read_exact(length) or b"{}")

    def set_activity(self, activity):
        """activity=None clears. Returns Discord's reply; raises on pipe errors."""
        if activity and not self.supports_status_display:
            activity.pop("status_display_type", None)
        payload = {"cmd": "SET_ACTIVITY", "args": {"pid": os.getpid(), "activity": activity},
                   "nonce": str(uuid.uuid4())}
        try:
            self._send(OP_FRAME, payload)
            _, data = self._recv()
        except (OSError, ConnectionError, struct.error):
            self.close()
            raise ConnectionError("lost connection to Discord")
        if data.get("evt") == "ERROR":
            msg = str(data.get("data", {}).get("message", ""))
            # older Discord builds don't know status_display_type -> retry without it
            if activity and "status_display_type" in activity:
                self.supports_status_display = False
                return self.set_activity(activity)
            raise ValueError(msg)
        return data
