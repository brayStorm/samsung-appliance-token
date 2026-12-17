# samsung-appliance-token

Fetch an authorization token from Samsung appliances that expose their
local control API on TCP port 8888, for use with
[LocalThings](https://github.com/mbillow/localthings) or any other
integration that needs a local "device token" instead of a SmartThings
cloud account.

This is a fork of
[brayStorm/samsung-appliance-token](https://github.com/brayStorm/samsung-appliance-token),
updated to run on modern Python (3.11+) and with extra logging to make
troubleshooting easier.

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
- `cert.pem`: a certificate (with its private key in the same PEM file)
  that the appliance's legacy API accepts. This is typically a fixed,
  shared certificate used by this class of appliance rather than one you
  generate yourself -- see [Obtaining `cert.pem`](#obtaining-certpem)
  below if you don't already have one.
- A terminal environment where you can run `curl` with an OpenSSL
  backend (see the [Windows notes](#windows-notes) below --
  Windows' built-in `curl.exe` uses Schannel and cannot load this
  certificate).
- The appliance and the machine you run this on must be on the same
  local network, with no firewall blocking port 8889 between them.

## Obtaining `cert.pem`

If your appliance model is a known case where LocalThings falls back to
this older API, check:

- [LocalThings' "Older appliances on TCP 8888" documentation](https://github.com/mbillow/localthings#older-appliances-on-tcp-8888)
- [LocalThings issue #435](https://github.com/mbillow/localthings/issues/435), which tracks what's known about these appliances and where credentials come from
- The [`smartthings-local`](https://github.com/QuiteYellow/SmartThings-Local) project, which documents the protocol this certificate is used with

Do not generate your own self-signed certificate for this step: the
appliance needs to recognize the specific certificate, so a freshly
generated one will not be accepted.

## Usage

1. Put `cert.pem` and `samsung_device_token_listener.py` in the same
   directory.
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
   Replace `<APPLIANCE_IP>` with the appliance's IP address, and
   `<THIS_MACHINE_IP>` with the IP address of the machine running the
   listener (the appliance sends the token back to whatever address you
   put in the `Host` header here, not necessarily the address you
   connect to):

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

Use a curl build with an OpenSSL backend instead, for example the one
bundled with [Git for Windows](https://git-scm.com/download/win). Find
its path with:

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

## Why the listener looks the way it does

Modern Python (3.12+) removed `ssl.wrap_socket()`, and modern OpenSSL
refuses certificates signed with weak hashing algorithms (such as MD5)
by default, which this certificate uses. `samsung_device_token_listener.py`
works around both: it builds an `ssl.SSLContext` explicitly and lowers
the security level (`SECLEVEL=0`) and minimum TLS version before loading
the certificate. This is deliberately narrow and only applied to this
one local, trusted listener -- it should not be reused for anything
exposed to the internet.

## Troubleshooting

- **Nothing arrives at the listener at all**: confirm Remote Control is
  on and the door is closed, check Windows Firewall isn't silently
  blocking inbound connections to Python, and double-check the `Host`
  header points at an IP address the appliance can actually route to.
- **TLS handshake errors in the listener's output**: these are now
  logged explicitly (`[TLS ERROR] ...`), which should show whether the
  appliance is rejecting the certificate, using an unsupported TLS
  version, or something else.
- **`PEM lib` error when starting the listener**: `cert.pem` doesn't
  contain both a certificate and a private key in the same file. Confirm
  with `grep BEGIN cert.pem` (or `Select-String -Path cert.pem -Pattern
  BEGIN` on Windows) -- you should see both `BEGIN CERTIFICATE` and
  `BEGIN PRIVATE KEY` (or `BEGIN RSA PRIVATE KEY`).

## License

Same as the upstream project this is forked from -- see the original
repository for license details.
