"""Local TLS verification; no real gateway or credentials are used."""
import importlib.util
import os
import shutil
import ssl
import subprocess
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest.mock import patch
from urllib.error import URLError
from urllib.request import Request


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b'ok')

    def log_message(self, *args):
        pass


@unittest.skipUnless(shutil.which('openssl'), 'openssl required')
class LocalTLSGatewayTest(unittest.TestCase):
    def test_trusted_hostname_and_wrong_hostname(self):
        with tempfile.TemporaryDirectory() as directory:
            cert, key = directory + '/cert.pem', directory + '/key.pem'
            subprocess.run(['openssl', 'req', '-x509', '-newkey', 'rsa:2048',
                            '-nodes', '-keyout', key, '-out', cert, '-days', '1',
                            '-subj', '/CN=localhost', '-addext', 'subjectAltName=DNS:localhost'],
                           check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            with patch.dict(os.environ, {'OPENCLAW_AGENT_ID': 'test'}):
                spec = importlib.util.spec_from_file_location('tls_adapter', 'buzz-acp.py')
                adapter = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(adapter)
            server = HTTPServer(('127.0.0.1', 0), Handler)
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.load_cert_chain(cert, key)
            server.socket = context.wrap_socket(server.socket, server_side=True)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                port = server.server_port
                with patch.object(adapter, 'OPENCLAW_CA_FILE', cert):
                    with adapter._open_gateway(Request(f'https://localhost:{port}/'), 5) as response:
                        self.assertEqual(response.read(), b'ok')
                    with self.assertRaises(URLError) as failure:
                        adapter._open_gateway(Request(f'https://127.0.0.1:{port}/'), 5)
                    self.assertIsInstance(failure.exception.reason, ssl.SSLCertVerificationError)
                with patch.object(adapter, 'OPENCLAW_CA_FILE', ''):
                    with self.assertRaises(URLError):
                        adapter._open_gateway(Request(f'https://localhost:{port}/'), 5)
            finally:
                server.shutdown()
                thread.join()
                server.server_close()
