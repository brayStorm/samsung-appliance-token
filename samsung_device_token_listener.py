"""
Samsung Appliance Device Token Listener
========================================

Some older Samsung appliances (roughly 2018-2022, e.g. washers, dryers,
wall ovens and some air conditioners) expose a legacy local HTTPS API on
TCP port 8888, instead of the newer CoAP/DTLS interface used by current
models.

To obtain a long-lived "device token" for that legacy API, you send a
POST request to the appliance's /devicetoken/request endpoint, with a
Host header pointing back at a machine of your choosing. The appliance
then opens a new HTTPS connection to that machine on port 8889 and POSTs
the token to it.

This script is that HTTPS listener: it accepts the appliance's inbound
connection on port 8889, performs the TLS handshake with verbose logging
(useful because these appliances can be picky about TLS versions and
certificate strength), and prints whatever the appliance sends so you can
copy the token out of it.

This is typically used as part of setting up the "LocalThings" Home
Assistant integration (https://github.com/mbillow/localthings) for
appliances that fall back to this older local API and ask for a device
token during setup.

Requirements
------------
- cert.pem: the certificate (and matching private key, in the same PEM
  file) that is also used as the client certificate when making the
  POST request to the appliance on port 8888. For known legacy Samsung
  appliances this is often a fixed, shared certificate rather than one
  you generate yourself. Consult the appliance/integration documentation
  for where to obtain it.
- This file must sit in the same directory you run the script from
  (or adjust the path passed to load_cert_chain below).

Usage
-----
1. Run this script: `python samsung_device_token_listener.py`
2. In a second terminal, send the token request to the appliance, e.g.:
     curl -k -H "Content-Type: application/json" \\
          -H "DeviceToken: xxxxxxxxxxx" \\
          --cert cert.pem \\
          -X POST https://<APPLIANCE_IP>:8888/devicetoken/request \\
          -H "Host: <THIS_MACHINE_IP>:8889" -v
3. Watch this script's output for the incoming POST request from the
   appliance; the device token will be in its body or headers.
"""

from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
import ssl
import re

# Port the appliance is told (via the Host header in the token request)
# to send the device token back to.
LISTEN_PORT = 8889

# Path to the certificate (and private key, combined in one PEM file)
# used for the TLS handshake with the appliance.
CERT_FILE = "cert.pem"


class RequestHandler(BaseHTTPRequestHandler):
    """Logs every request it receives and replies with a bare 200 OK.

    The appliance only needs an acknowledgement; it does not care about
    the response body, so every handler below returns an empty 200.
    """

    def do_GET(self):
        print("\n----- GET request ----->")
        print("Path:", self.path)
        print("Headers:\n", self.headers)
        self._send_empty_ok()

    def do_POST(self):
        # Belt-and-braces: BaseHTTPRequestHandler already parses
        # Content-Length into self.headers, but we re-extract it with a
        # regex here as well, in case a non-standard appliance sends a
        # malformed or duplicated header that confuses the normal parser.
        match = re.search(r"Content-Length:\s*(\d+)", str(self.headers), re.IGNORECASE)
        content_length = int(match.group(1)) if match else 0
        body = self.rfile.read(content_length) if content_length > 0 else b""

        print("\n----- POST request ----->", flush=True)
        print("Path:", self.path, flush=True)
        print("Content-Length found:", content_length, flush=True)
        print("Body:", body.decode(errors="ignore"), flush=True)
        # This is usually where the device token itself shows up, either
        # in the body (commonly JSON) or in a header such as
        # "DeviceToken". Check self.headers too if the body is empty.

        self._send_empty_ok()

    # PUT is handled the same way as POST, in case the appliance uses it.
    do_PUT = do_POST

    def _send_empty_ok(self):
        self.send_response(200)
        self.send_header("Content-Length", "0")
        self.end_headers()


class DebugHTTPSServer(ThreadingHTTPServer):
    """An HTTPS server that logs TCP connections and TLS handshake
    results before handing the connection off to the request handler.

    This is more verbose than wrapping the server's listening socket
    once with ssl.SSLContext.wrap_socket(), because it performs the
    handshake per incoming connection and reports failures individually,
    which makes it much easier to see whether the appliance is even
    reaching this machine, and if so, why a handshake might fail
    (e.g. an unsupported TLS version or cipher).
    """

    def __init__(self, server_address, handler_class, ssl_context):
        super().__init__(server_address, handler_class)
        self.ssl_context = ssl_context

    def get_request(self):
        conn, addr = self.socket.accept()
        print(f"\n[TCP] Incoming connection from {addr[0]}:{addr[1]}", flush=True)
        try:
            ssl_conn = self.ssl_context.wrap_socket(conn, server_side=True)
            print(f"[TLS] Handshake succeeded ({ssl_conn.version()})", flush=True)
            return ssl_conn, addr
        except ssl.SSLError as e:
            print(f"[TLS ERROR] Handshake rejected from {addr[0]}: {e}", flush=True)
            conn.close()
            raise


def build_ssl_context() -> ssl.SSLContext:
    """Builds an SSLContext tolerant enough for older Samsung appliances.

    These appliances can present certificates signed with weak hashing
    algorithms (e.g. MD5) and may only speak old TLS versions. Modern
    OpenSSL refuses both by default, so we deliberately relax the
    security level and minimum TLS version here. This should only be
    done for this narrow, local, trusted use case -- never reuse this
    context for anything exposed to the wider internet.
    """
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1
    context.set_ciphers("ALL:@SECLEVEL=0")
    context.load_cert_chain(certfile=CERT_FILE)
    return context


def main():
    context = build_ssl_context()
    server = DebugHTTPSServer(("", LISTEN_PORT), RequestHandler, context)
    print(f"Debug listener active on https://0.0.0.0:{LISTEN_PORT}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
