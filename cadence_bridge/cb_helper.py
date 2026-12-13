"""TCP helper spawned by skill_server.il inside the Virtuoso host.

SKILL has no public listen-socket API, so this process owns the socket and
relays expressions to Virtuoso over stdin/stdout pipes:

    client --(4-byte length + SKILL expr)--> helper
    helper --(base64 line)--> SKILL evalstring
    SKILL  --(base64 line)--> helper
    helper --(4-byte length + result)--> client

Binds to 127.0.0.1 only; reach it through an SSH tunnel. It evaluates
arbitrary SKILL for whoever connects, so never expose the port directly.
"""

import base64
import socket
import struct
import sys


def recv_exact(conn: socket.socket, n: int) -> bytes:
    buf = b""
    while len(buf) < n:
        chunk = conn.recv(n - len(buf))
        if not chunk:
            raise ConnectionError("client disconnected")
        buf += chunk
    return buf


def main() -> None:
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 18765
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind(("127.0.0.1", port))
    server.listen(1)
    while True:
        conn, _ = server.accept()
        try:
            while True:
                (length,) = struct.unpack(">I", recv_exact(conn, 4))
                expr = recv_exact(conn, length)
                sys.stdout.write(base64.b64encode(expr).decode() + "\n")
                sys.stdout.flush()
                reply_line = sys.stdin.readline()
                if not reply_line:
                    raise ConnectionError("Virtuoso side closed")
                result = base64.b64decode(reply_line.strip())
                conn.sendall(struct.pack(">I", len(result)) + result)
        except (ConnectionError, BrokenPipeError):
            conn.close()


if __name__ == "__main__":
    main()
