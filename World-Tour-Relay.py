#!/usr/bin/env python3
"""Optional trusted-network World Tour relay. Run with python3 and --bind <LAN or VPN address>."""
import argparse
import re
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import BoundedSemaphore
from socketserver import ThreadingMixIn, TCPServer
from threading import Lock

# Only transient, bounded integer car states. Sessions time out even after
# abrupt app closures. No accounts, uploads, logging or remote save writes.
limits = [(0, 9999), (1, 999999999), (-1740000, 1740000), (-1380000, 1380000),
          (-30000, 30000), (0, 6284), (1, 12), (1, 6), (-300, 300), (0, 3000)]
rooms = {}
lock = Lock()

def exchange(path, now):
    if len(path) > 150 or not path.startswith('/tour/1/'):
        return
    values = path[8:].split('/')
    if len(values) != len(limits) or any(not re.fullmatch('-?[0-9]{1,9}', v) for v in values):
        return
    data = list(map(int, values))
    if any(not lo <= v <= hi for v, (lo, hi) in zip(data, limits)):
        return
    room, user = data[:2]
    with lock:
        for key, members in list(rooms.items()):
            for uid, (stamp, _) in list(members.items()):
                if now - stamp > 4:
                    del members[uid]
            if not members:
                del rooms[key]
        if room not in rooms and len(rooms) >= 64:
            return 'BUSY\n'
        members = rooms.setdefault(room, {})
        if len(members) >= 8 and user not in members:
            return 'BUSY\n'
        members[user] = now, ','.join(map(str, data[1:])) + '\n'
        return 'TOUR1\n' + ''.join(row for uid, (_, row) in members.items() if uid != user)

class Handler(BaseHTTPRequestHandler):
    def setup(self):
        self.request.settimeout(2)
        super().setup()

    def log_message(self, *args):
        pass

    def do_GET(self):
        response = exchange(self.path, time.monotonic())
        if not response:
            self.send_error(400)
            return
        data = response.encode('ascii')
        self.send_response(200)
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Type', 'text/plain')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

class Relay(ThreadingMixIn, HTTPServer):
    daemon_threads = True
    request_queue_size = 32
    workers = BoundedSemaphore(24)

    def server_bind(self):
        TCPServer.server_bind(self)

    def process_request(self, request, address):
        if not self.workers.acquire(False):
            self.shutdown_request(request)
            return
        super().process_request(request, address)

    def process_request_thread(self, request, address):
        try:
            super().process_request_thread(request, address)
        finally:
            self.workers.release()

if __name__ == '__main__':
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument('--bind', default='127.0.0.1')
    with Relay((args.parse_args().bind, 35837), Handler) as server:
        print('World Tour ready on %s:%d' % server.server_address, flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
