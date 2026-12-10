#!/usr/bin/env python3
"""Tiny local webhook receiver for the proof scripts: appends each alert's text to a file.

Usage: hook_server.py PORT OUTPUT_FILE
"""
import json
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer

port, output = int(sys.argv[1]), sys.argv[2]


class Hook(BaseHTTPRequestHandler):
    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("Content-Length", "0")))
        try:
            text = json.loads(body.decode("utf-8")).get("content", "")
        except (ValueError, AttributeError):
            text = "UNREADABLE: " + repr(body[:200])
        with open(output, "a", encoding="utf-8") as handle:
            handle.write(text.replace("\n", " ") + "\n")
        self.send_response(204)
        self.end_headers()

    def log_message(self, *args):
        pass


HTTPServer(("127.0.0.1", port), Hook).serve_forever()
