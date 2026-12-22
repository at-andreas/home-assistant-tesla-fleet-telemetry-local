# 0.1.0

- Package the pinned official Tesla Fleet Telemetry v0.9.4 receiver as an independent Home Assistant app.
- Read TLS assets from a read-only SSL mount, verify CA trust, hostname and key pairing before starting.
- Drop privileges before launching the receiver; expose only the vehicle mTLS listener.
- Publish decoded data, connectivity, alerts and errors to the existing internal authenticated MQTT broker.
- No separate VPS, remote broker, reverse HTTP proxy or Home Assistant API token required.
