import http.client
import socket
import ssl

washer_ip = "IP ADRESS APPLIANCE" # replace with your appliance's IP address

# Set the LAN IP of this PC to the same subnet as the appliance
with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
    s.connect((washer_ip, 8888))
    my_ip = s.getsockname()[0]

print("Send with Host header (your LAN IP):", my_ip)

context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
context.minimum_version = ssl.TLSVersion.TLSv1
context.check_hostname = False
context.verify_mode = ssl.CERT_NONE
context.set_ciphers("ALL:@SECLEVEL=0")
context.load_cert_chain(certfile="cert.pem")

conn = http.client.HTTPSConnection(washer_ip, 8888, context=context, timeout=15)
headers = {
    "Host": my_ip,
    "Content-Type": "application/json",
    "DeviceToken": "xxxxxxxxxxx",
}
conn.request("POST", "/devicetoken/request", headers=headers)
resp = conn.getresponse()
print("Status:", resp.status, resp.reason)
print("Body:", resp.read().decode(errors="ignore"))
conn.close()