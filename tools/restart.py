"""Restarts the desk server with the current code. tools/start.py brings it back within 15 seconds."""
import sys
import time
import urllib.request

URL = "http://localhost:10480/"
try:
    urllib.request.urlopen(urllib.request.Request(URL + "restart", data=b""), timeout=5)
except OSError:
    sys.exit("The desk server is not running. Start it with tools/start.py.")
time.sleep(1)
for _ in range(60):
    try:
        urllib.request.urlopen(URL, timeout=2)
        sys.exit(print("running again"))
    except OSError:
        time.sleep(0.5)
sys.exit("It did not come back. See data/servers.log.")
