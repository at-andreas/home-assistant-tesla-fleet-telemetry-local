#!/usr/bin/env python3
"""Validate HA app options and launch the official Tesla receiver as an unprivileged user."""
import ipaddress
import json
import os
from pathlib import Path
import re
import ssl
import subprocess
import sys
import tempfile

UPSTREAM_VERSION = "v0.9.4"
APP_VERSION = "0.1.0"
RECEIVER_PORT = 8443
TOPIC_BASE = "tesla/telemetry"
RECEIVER_UID = 65532
RECEIVER_GID = 65532


def require_dns_name(value):
    if not isinstance(value, str) or not re.fullmatch(
        r"(?=.{1,253}$)(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+"
        r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?", value
    ):
        raise ValueError("Set hostname to a fully qualified DNS name (without scheme or port).")
    return value.lower()


def broker_address(host, port):
    if not isinstance(port, int) or isinstance(port, bool) or not 1 <= port <= 65535:
        raise ValueError("Invalid MQTT broker port.")
    if not isinstance(host, str) or not host:
        raise ValueError("Set mqtt_host to the internal broker hostname or IP address.")
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        if not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9.-]{0,251}[A-Za-z0-9])?", host):
            raise ValueError("Invalid MQTT host. Use a hostname or IP address, not a URL.") from None
        return f"{host}:{port}"
    return f"[{host}]:{port}" if address.version == 6 else f"{host}:{port}"


def certificate_file(ssl_directory, filename):
    if not isinstance(filename, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", filename):
        raise ValueError("Use a certificate filename in /ssl, not an absolute path or subdirectory.")
    file = ssl_directory / filename
    if not file.is_file() or file.stat().st_size == 0 or file.stat().st_size > 65536:
        raise ValueError(f"Missing, empty or oversized certificate/key file: {filename} in /ssl.")
    return file


def validate_tls(hostname, certificate, key, ca):
    # The same public CA is sent to the vehicle by Tesla Service. Never use a private key as CA.
    if b"PRIVATE KEY" in ca.read_bytes() or b"-----BEGIN CERTIFICATE-----" not in ca.read_bytes():
        raise ValueError("CA file must contain only public PEM certificate(s).")
    try:
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(certificate, key, password="")
    except (OSError, ssl.SSLError):
        raise ValueError("TLS certificate/key are invalid, encrypted or do not match.") from None
    # Verify the exact supplied trust bundle, hostname and validity; no fallback to system roots.
    result = subprocess.run(
        ["openssl", "verify", "-no-CApath", "-no-CAstore", "-CAfile", str(ca),
         "-untrusted", str(certificate), "-purpose", "sslserver", "-verify_hostname",
         hostname, str(certificate)], capture_output=True, timeout=10, check=False
    )
    if result.returncode:
        raise ValueError("TLS certificate does not validate for hostname with the configured CA. Check the full chain, expiry, hostname and CA file.")


def build_config(options, ssl_directory, runtime_directory):
    hostname = require_dns_name(options.get("hostname"))
    broker = broker_address(options.get("mqtt_host"), options.get("mqtt_port"))
    username, password = options.get("mqtt_username"), options.get("mqtt_password")
    if not isinstance(username, str) or not username or not isinstance(password, str) or not password:
        raise ValueError("Set an authenticated MQTT username and password in the app configuration.")
    certificate = certificate_file(ssl_directory, options.get("certfile"))
    key = certificate_file(ssl_directory, options.get("keyfile"))
    ca = certificate_file(ssl_directory, options.get("ca_file"))
    validate_tls(hostname, certificate, key, ca)
    # Copy into an ephemeral, protected directory so the receiver does not need root access to /ssl.
    runtime_cert = runtime_directory / "server-fullchain.pem"
    runtime_key = runtime_directory / "server-key.pem"
    runtime_cert.write_bytes(certificate.read_bytes())
    runtime_key.write_bytes(key.read_bytes())
    config = {
        "host": "0.0.0.0",
        "port": RECEIVER_PORT,
        "log_level": "warn",
        "json_log_enable": True,
        "namespace": "tesla_telemetry",
        "reliable_ack": True,
        "reliable_ack_sources": {"V": "mqtt"},
        "transmit_decoded_records": True,
        "rate_limit": {"enabled": True, "message_interval_time": 30, "message_limit": 1000},
        "records": {"V": ["mqtt"], "connectivity": ["mqtt"], "alerts": ["mqtt"], "errors": ["mqtt"]},
        # Do not override Tesla's bundled vehicle client-certificate trust roots.
        "tls": {"server_cert": str(runtime_cert), "server_key": str(runtime_key)},
        "mqtt": {
            "broker": broker, "client_id": "tesla-fleet-telemetry-ha", "username": username,
            "password": password, "topic_base": TOPIC_BASE, "qos": 1, "retained": False
        },
    }
    return hostname, broker, config


def main():
    os.umask(0o077)
    if os.geteuid() != 0:
        raise ValueError("The HA startup wrapper must initially run as root to read protected TLS files.")
    options = json.loads(Path("/data/options.json").read_text())
    if not isinstance(options, dict):
        raise ValueError("Invalid HA app options.")
    runtime = Path(tempfile.mkdtemp(prefix="tesla-fleet-telemetry-", dir="/run"))
    hostname, broker, config = build_config(options, Path("/ssl"), runtime)
    config_file = runtime / "config.json"
    config_file.write_text(json.dumps(config))
    for file in runtime.iterdir():
        os.chown(file, 0, RECEIVER_GID)
        file.chmod(0o440)
    os.chown(runtime, 0, RECEIVER_GID)
    runtime.chmod(0o750)
    print(f"Tesla Fleet Telemetry HA {APP_VERSION} | official receiver {UPSTREAM_VERSION}", flush=True)
    print(f"TLS chain validated for {hostname}; receiver port {RECEIVER_PORT}; MQTT broker {broker}.", flush=True)
    print("Starting official mTLS receiver with unprivileged UID/GID 65532. No credentials or vehicle data are logged by this wrapper.", flush=True)
    os.setgroups([])
    os.setgid(RECEIVER_GID)
    os.setuid(RECEIVER_UID)
    binary = "/usr/local/bin/fleet-telemetry"
    os.execv(binary, [binary, f"-config={config_file}"])


if __name__ == "__main__":
    try:
        main()
    except ValueError as error:
        print(f"Configuration error: {error}", file=sys.stderr, flush=True)
        raise SystemExit(1) from None
    except (OSError, subprocess.SubprocessError):
        print("Startup failed. Check certificate files, permissions and the application configuration.", file=sys.stderr, flush=True)
        raise SystemExit(1) from None
