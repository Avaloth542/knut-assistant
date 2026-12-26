"""Shows the link that pairs the iPhone app with this server, also as a QR code. It holds the key: whoever has it can use
the server from the same network. On an Android phone, tools/install_phone.py does this over the cable.

python tools/pair_phone.py                       with this computer's address
python tools/pair_phone.py --host 192.0.2.20   with another one
"""
import argparse
import socket
import sys
from pathlib import Path
from urllib.parse import urlencode

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "server"))
import config
from cert import certificate


def link(host, port, key, pin) -> str:
    return "knut://pair?" + urlencode({"host": host, "port": port, "key": key, "pin": pin})


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--host")
    a = p.parse_args()
    cfg = config.load()
    # The Raspberry Pi announces its name in the network, which stays the same when its address changes.
    host = a.host or (socket.gethostname() + ".local" if cfg.hub else cfg.host)
    if not cfg.key or not host:
        sys.exit("Run python tools/setup.py first.")
    url = link(host, cfg.port, cfg.key, certificate()[2])
    try:
        import segno
        segno.make(url, error="l").terminal(compact=True)
    except ImportError:
        print("(pip install segno shows a QR code here)")
    print("Scan the code with the iPhone's camera or in the app, or paste this link there. Show it to nobody else:\n")
    print(url)


if __name__ == "__main__":
    main()
