"""Offline regression tests for the startup configuration and public TLS chain."""
from pathlib import Path
import subprocess
import tempfile
import unittest

from start import build_config, broker_address


def openssl(*args):
    subprocess.run(["openssl", *map(str, args)], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


class TestReceiverConfig(unittest.TestCase):
    def test_tls_and_configuration(self):
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            ssl = folder / "ssl"
            runtime = folder / "run"
            ssl.mkdir()
            runtime.mkdir()
            ca = ssl / "ca.pem"
            ca_key = folder / "ca.key"
            key = ssl / "key.pem"
            cert = ssl / "fullchain.pem"
            csr = folder / "leaf.csr"
            leaf = folder / "leaf.pem"
            ext = folder / "ext"
            ext.write_text("basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature,keyEncipherment\nextendedKeyUsage=serverAuth\nsubjectAltName=DNS:telemetry.example.test\n")
            openssl("req", "-x509", "-nodes", "-newkey", "rsa:2048", "-keyout", ca_key, "-out", ca, "-days", "2", "-subj", "/CN=Test CA",
                    "-addext", "basicConstraints=critical,CA:TRUE", "-addext", "keyUsage=critical,keyCertSign,cRLSign")
            openssl("req", "-new", "-nodes", "-newkey", "rsa:2048", "-keyout", key, "-out", csr, "-subj", "/CN=telemetry.example.test")
            openssl("x509", "-req", "-in", csr, "-CA", ca, "-CAkey", ca_key, "-CAcreateserial", "-out", leaf, "-days", "1", "-extfile", ext)
            cert.write_bytes(leaf.read_bytes() + ca.read_bytes())
            options = {"hostname": "telemetry.example.test", "certfile": cert.name, "keyfile": key.name,
                       "ca_file": ca.name, "mqtt_host": "core-mosquitto", "mqtt_port": 1883,
                       "mqtt_username": "test_receiver", "mqtt_password": "test_only"}
            host, broker, config = build_config(options, ssl, runtime)
            self.assertEqual(host, "telemetry.example.test")
            self.assertEqual(broker, "core-mosquitto:1883")
            self.assertEqual(config["port"], 8443)
            self.assertEqual(config["mqtt"]["topic_base"], "tesla/telemetry")
            self.assertEqual(config["mqtt"]["qos"], 1)
            self.assertFalse(config["mqtt"]["retained"])
            self.assertEqual(config["reliable_ack_sources"], {"V": "mqtt"})
            self.assertNotIn("ca", config["tls"])
            self.assertEqual(Path(config["tls"]["server_key"]).read_bytes(), key.read_bytes())
            wrong_ca = ssl / "wrong.pem"
            openssl("req", "-x509", "-nodes", "-newkey", "rsa:2048", "-keyout", folder / "wrong.key",
                    "-out", wrong_ca, "-days", "2", "-subj", "/CN=Wrong CA", "-addext", "basicConstraints=critical,CA:TRUE")
            for invalid in (
                {"hostname": "other.example.test"}, {"hostname": "https://telemetry.example.test"},
                {"ca_file": wrong_ca.name}, {"ca_file": "../ca.pem"}, {"ca_file": key.name},
                {"keyfile": "missing.pem"}, {"keyfile": ca.name}, {"mqtt_password": ""},
                {"mqtt_port": 0}, {"mqtt_port": True}, {"mqtt_host": "http://broker"}
            ):
                with self.subTest(invalid=invalid):
                    with self.assertRaises(ValueError):
                        build_config(options | invalid, ssl, runtime)

    def test_ipv6_broker_address(self):
        self.assertEqual(broker_address("2001:db8::1", 1883), "[2001:db8::1]:1883")


if __name__ == "__main__":
    unittest.main()
