# Tesla Fleet Telemetry 0.1.0

Home Assistant app wrapping the official Tesla Fleet Telemetry receiver v0.9.4 for ARM64 and AMD64. It accepts vehicle mTLS connections and publishes decoded records to a local, authenticated MQTT broker. Tesla Service 0.3.3 subscribes to those records and exposes supported data as Home Assistant MQTT entities. The app does not perform OAuth, polling, vehicle wake-ups or commands.

## Network design

Vehicle -> public TCP 443 -> router NAT -> HA host TCP 8443 -> Fleet Telemetry -> internal Mosquitto -> Tesla Service -> HA MQTT Discovery.

A publicly reachable IP, a DNS-only hostname and a matching public TLS certificate are required. A conventional HTTP Cloudflare Tunnel cannot terminate this vehicle mTLS connection. The existing OAuth/health and HA HTTP tunnels remain independent. Do not expose MQTT, Ingress or the HA UI to the Internet.

## Setup

1. Install the local app by copying this complete directory to the HA local apps directory (`addons/tesla_fleet_telemetry`). Refresh the app store, then install.
2. Issue a certificate for the distinct DNS hostname, e.g. `telemetry.akweb.at`, using ACME DNS-01. Supply the complete PEM chain and corresponding private key in `/ssl`; also supply the public CA root certificate or root bundle matching that chain. The CA file is shared with Tesla Service for the signed vehicle configuration. Never include a private key in the CA file.
3. Configure the hostname, three filenames, and authenticated MQTT login. Keep `core-mosquitto:1883` internal. Prefer a dedicated receiver account; where ACLs are configured, allow it to publish to `tesla/telemetry/#` and Tesla Service to subscribe.
4. Enable host port 8443 in the Network section. Start the app and confirm that the TLS chain validates. Set the router to forward external TCP 443 to HA port 8443 and point the DNS-only hostname to the public IP. Update the DNS A record when a dynamic public IP changes. Do not publish an AAAA record unless IPv6 routing and firewall access have been independently configured.
5. Update (do not uninstall) Tesla Service to 0.3.3, retaining existing OAuth settings. Set its `mqtt_enabled: true`, existing MQTT broker credentials, `telemetry_mqtt_source: local`, `telemetry_host` to the public hostname, `telemetry_port: 443`, and `telemetry_ca_file` to the same CA filename.
6. In Tesla Service, retrieve/select the vehicle and pair the virtual key if needed. Check Fleet status. Configure a small telemetry profile and explicitly confirm. Check the configuration/error endpoints and monitor the telemetry signal count and timestamp in the private UI. Only reduce scheduled REST polling after data is flowing.

The wrapper checks that the key matches the chain, that the hostname is correct, and that the actual certificate chains to the supplied CA. It preserves the receiver's bundled vehicle client-certificate trust roots. The process drops privileges before starting the official binary. The receiver uses MQTT QoS 1, non-retained raw messages and reliable acknowledgement for V records. The service persists supported last-known readings. Raw topics may contain private vehicle data including location; protect the broker and backups.

## Maintenance

Maintain the DNS record and renew TLS certificates before expiry. Restart this app after certificate renewal to load updated files. If the CA root changes, update the CA file and reconfigure the vehicle using Tesla Service. To stop streaming, remove the vehicle's configuration using Tesla Service before stopping the receiver. Check Tesla API billing and failed-stream diagnostics. Values only stream when the vehicle reports them; unchanged signals need not be retransmitted periodically.

## Verification and limitations

Local wrapper tests validate certificates, hostname, access paths and generated config. The upstream image pull, HA Supervisor/ARM64 container runtime and actual vehicle connection need validation on the target device. The official image version is pinned to v0.9.4. No claim is made that every raw telemetry field is mapped to a Home Assistant entity.

## References

- https://developer.tesla.com/docs/fleet-api/fleet-telemetry
- https://developer.tesla.com/docs/fleet-api/virtual-keys/developer-guide
- https://github.com/teslamotors/fleet-telemetry
- https://github.com/teslamotors/fleet-telemetry/tree/main/datastore/mqtt
- https://github.com/home-assistant/app-letsencrypt/blob/main/letsencrypt/DOCS.md
- https://letsencrypt.org/certificates/
