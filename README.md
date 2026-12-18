# samsung-appliance-token

Fetch an authorization token from Samsung appliances that expose their
local control API on TCP port 8888, for use with
[LocalThings](https://github.com/mbillow/localthings) or any other
integration that needs a local "device token" instead of a SmartThings
cloud account.

This is a fork of
[brayStorm/samsung-appliance-token](https://github.com/brayStorm/samsung-appliance-token),
updated to run on modern Python (3.11+) and with extra logging to make
troubleshooting easier. The `cert.pem` from the original project is
included directly in this repository, so there is no separate download
step.

## Background

Some Samsung appliances from roughly 2018-2022 (certain washers, dryers,
wall ovens and air conditioners) don't speak the newer CoAP/DTLS local
protocol. Instead they expose an older HTTPS API on port 8888. To
authenticate against that API you need a **device token**, which the
appliance itself can issue if you ask it to.

### Where this fits with LocalThings

If you're setting up one of these appliances in the
[LocalThings](https://github.com/mbillow/localthings) Home Assistant
integration, its setup flow already tries to request this token for you
automatically: it listens on port 8889 on the machine running Home
Assistant and asks the appliance to send the token there.

That automatic step only works if the appliance can actually reach your
Home Assistant instance on port 8889 (same network, no blocking
firewall). If it can't -- for example because Home Assistant runs
somewhere the appliance's network can't reach, or a firewall is in the
way -- LocalThings' setup screen says so, and offers a text field to
paste in a token obtained another way. This repository is that "another
way": you run a listener for port 8889 on a machine the appliance *can*
reach (e.g. your own PC, on the same Wi-Fi), fetch the token yourself,
and paste it into that field.

## Requirements

- Python 3.11 or newer
- `cert.pem`, included in this repository. It's the same certificate
  (with its private key in the same PEM file) used by the original
  [brayStorm/samsung-appliance-token](https://github.com/brayStorm/samsung-appliance-token)
  project, and is accepted by this class of appliance's legacy API. Do
  not replace it with a self-signed certificate of your own: the
  appliance needs to recognize this specific certificate, so a freshly
  generated one will not be accepted.
- The appliance and the machine you run this on must be on the same
  local network, with no firewall blocking port 8889 between them.

Sending the token request itself (step 5 below) can be done in one of
two ways:

- **`request_device_token.py`** (recommended): a small pure-Python
  script included in this repository. No extra tools needed, and it
  works identically on Windows, macOS and Linux.
- **`curl`**, if you prefer the command line and already have a build
  with an OpenSSL backend available (see the
  [Windows notes](#windows-notes) below -- Windows' built-in `curl.exe`
  uses Schannel and cannot load this certificate).

## Usage

1. Put `cert.pem`, `samsung_device_token_listener.py` and
   `request_device_token.py` in the same directory.
2. On the appliance, switch on **Remote Control** (sometimes called
   **Smart Control**) and make sure the door is closed. Without this,
   the appliance drops off Wi-Fi within minutes and never answers the
   token request.
3. Open two terminal windows in that directory.
4. In the first window, start the listener:

   ```bash
   python samsung_device_token_listener.py
   ```

   You should see:

   ```
   Debug listener active on https://0.0.0.0:8889
   ```

5. In the second window, send the token request to the appliance.
   If you don't already know the appliance's IP address, find it one of
   these ways:

   - **SmartThings app**: open the appliance, then its device settings
     / "more options" screen, which usually shows its network details
     including the IP address.
   - **Your router's admin page**: look for a list of connected devices
     (sometimes called "DHCP clients" or "connected devices") and find
     the entry matching the appliance's name or MAC address.
   - **A network scanner**, if the above aren't available, e.g. the
     [Fing](https://www.fing.com/) app, or `arp -a` (Windows/macOS/Linux)
     after the appliance has been active on the network recently.

   Once you have it, open `request_device_token.py` and set `washer_ip`
   to the appliance's IP address:

   ```python
   washer_ip = "192.168.0.13"  # replace with your appliance's IP address
   ```

   Then run the script:

   ```bash
   python request_device_token.py
   ```

   The script figures out which of your own IP addresses is on the same
   network as the appliance and sends that as the `Host` header
   automatically, so the appliance knows where to send the token back
   to. It prints that IP address, followed by the appliance's HTTP
   response, for example:

   ```
   Send with Host header (your LAN IP): 192.168.0.16
   Status: 200 OK
   Body:
   ```

   A 200 response here just means the appliance accepted the request,
   not that the token has arrived yet -- that shows up in the listener's
   window, in the next step.

   Prefer the command line? The same request with `curl` looks like
   this (replace `<APPLIANCE_IP>` with the appliance's IP address, and
   `<THIS_MACHINE_IP>` with the IP address of the machine running the
   listener):

   ```bash
   curl -k -H "Content-Type: application/json" \
        -H "DeviceToken: xxxxxxxxxxx" \
        --cert cert.pem \
        -X POST https://<APPLIANCE_IP>:8888/devicetoken/request \
        -H "Host: <THIS_MACHINE_IP>:8889" -v
   ```

6. Within about a minute and a half, the appliance should open a
   connection back to the listener. Watch the first window: it logs the
   incoming TCP connection, the TLS handshake result, and the full
   request, including the device token (usually in the request body or
   in a `DeviceToken` header).
7. Copy the token out of that output.

### Using the token with LocalThings

Paste the token into the **Device token** field on LocalThings' setup
screen for this appliance, and submit. LocalThings also needs the same
`cert.pem` for ongoing communication with the appliance -- see
LocalThings' own documentation for where to place it in your Home
Assistant configuration.

### Confirming the token works (optional)

```bash
curl -m 8 -k -H "Content-Type: application/json" \
     -H "Authorization: Bearer <TOKEN>" \
     --cert cert.pem \
     -X GET https://<APPLIANCE_IP>:8888/devices/0/operation
```

A successful call returns JSON describing the appliance's current
operation.

## Windows notes

Windows' built-in `curl.exe` uses the Schannel TLS backend, which cannot
import this PEM certificate and fails with an error such as:

```
schannel: Failed to import cert file cert.pem, last error is 0x80092002
```

This is the main reason `request_device_token.py` exists: it uses
Python's own `ssl` module (OpenSSL-backed) instead of the system's
`curl`, so this error doesn't come up at all. On Windows, prefer the
Python script over `curl` for this reason.

If you do want to use `curl` on Windows anyway, use a build with an
OpenSSL backend, for example the one bundled with
[Git for Windows](https://git-scm.com/download/win). Find its path with:

```powershell
Get-ChildItem -Path "C:\Program Files\Git" -Filter curl.exe -Recurse
```

and call it with its full path, e.g.:

```powershell
& "C:\Program Files\Git\<path found above>\curl.exe" -k --ciphers "DEFAULT:@SECLEVEL=0" `
    -H "Content-Type: application/json" -H "DeviceToken: xxxxxxxxxxx" `
    --cert cert.pem -X POST https://<APPLIANCE_IP>:8888/devicetoken/request `
    -H "Host: <THIS_MACHINE_IP>:8889" -v
```

The `--ciphers "DEFAULT:@SECLEVEL=0"` flag is needed for the same reason
described below: modern OpenSSL refuses the weak signature on this
certificate unless the security level is explicitly lowered.

## Why the scripts look the way they do

Modern Python (3.12+) removed `ssl.wrap_socket()`, and modern OpenSSL
refuses certificates signed with weak hashing algorithms (such as MD5)
by default, which this certificate uses. Both
`samsung_device_token_listener.py` and `request_device_token.py` work
around this the same way: they build an `ssl.SSLContext` explicitly and
lower the security level (`SECLEVEL=0`) and minimum TLS version before
loading the certificate. This is deliberately narrow and only applied to
this one local, trusted exchange with the appliance -- it should not be
reused for anything exposed to the internet.

`request_device_token.py` also determines your machine's own LAN IP
address automatically, by opening a UDP socket toward the appliance and
reading back which local address the OS chose for that route (no actual
UDP packet needs to arrive for this to work). That address is then sent
as the `Host` header, so the appliance knows where on the network to
send the token back to -- this avoids having to look up and hardcode
your machine's IP by hand, which is especially handy if it changes
between runs (e.g. DHCP) or if your machine has several network
interfaces and it's not obvious which one is on the appliance's network.

## Troubleshooting

- **Nothing arrives at the listener at all**: confirm Remote Control is
  on and the door is closed, check Windows Firewall isn't silently
  blocking inbound connections to Python, and double-check the `Host`
  header points at an IP address the appliance can actually route to.
- **TLS handshake errors in the listener's output**: these are now
  logged explicitly (`[TLS ERROR] ...`), which should show whether the
  appliance is rejecting the certificate, using an unsupported TLS
  version, or something else.
- **`PEM lib` error when starting the listener or running
  `request_device_token.py`**: `cert.pem` doesn't contain both a
  certificate and a private key in the same file. Confirm with `grep
  BEGIN cert.pem` (or `Select-String -Path cert.pem -Pattern BEGIN` on
  Windows) -- you should see both `BEGIN CERTIFICATE` and `BEGIN
  PRIVATE KEY` (or `BEGIN RSA PRIVATE KEY`).
- **`request_device_token.py` prints an unexpected LAN IP, or times
  out**: this usually means the appliance isn't reachable on the network
  the script guessed, or your machine has multiple network interfaces
  (e.g. Wi-Fi and a VPN) and the OS picked the wrong one for the route to
  the appliance. Double-check `washer_ip` is correct and that the
  appliance and this machine are actually on the same subnet.

## License

Same as the upstream project this is forked from -- see the original
repository for license details.
