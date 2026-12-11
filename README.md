# nibe-service-usb — strict read-only fork

Local monitoring of NIBE F1226 heat pumps through the service USB port and Home Assistant, without active pump control.

This is a safety-focused fork of [tumik/nibe-service-usb](https://github.com/tumik/nibe-service-usb), intended for dedicated Linux gateway deployment. The heat pump retains responsibility for heating, hot water and additional electric heating.

> [!WARNING]
> The service interface is undocumented and unsupported by NIBE. Read-only filtering reduces risk but does not guarantee safe operation on all hardware or firmware. Use at your own risk.

## Read-only architecture

| Layer | Behaviour |
|---|---|
| USB transport | Fail-closed command allowlist; register writes, RAM reads and writes, and unknown commands are rejected. |
| TCP API | Authentication, sensor subscriptions, status, heartbeat and refresh are permitted. Pump control requests are rejected. |
| Watchdog | Reports Home Assistant connectivity; does not change pump settings on connection loss. |
| Application | Active control is disabled; firmware-dependent RAM sensors are excluded from polling. |

The fork retains upstream console arming/disarming support to reduce the risk of a console hang during a USB reset. An unexpected reset can still cause communication problems. Stop the service cleanly before disconnecting the cable or servicing the gateway.

## Monitoring

- Outdoor, supply and return temperatures; brine inlet and outlet temperatures.
- Compressor state, operating hours and starts.
- Register-based degree minutes.
- Hot water temperatures (BT6 and BT7), operating mode and periodic increase status.
- Electric additional heating power, step and time-factor counters.
- Circulation pump status and speed, alarms and communication diagnostics.
- Refrigerant circuit temperatures and available operating counters.

Sensor availability and interpretation can depend on firmware and configuration. Additional diagnostic sensors may require enabling diagnostic polling.

## Physical hardware validation

| Component | Tested configuration |
|---|---|
| Heat pump | NIBE F1226-8 |
| Display firmware | 7994R7 (current; upgraded from 7994R6) |
| Gateway | Raspberry Pi 4, PoE deployment |
| Operating system | Raspberry Pi OS Lite (64-bit) |
| Integration | Upstream Home Assistant companion integration |

As of December 2026, the gateway has been used on physical hardware in normal household operation. Monitoring of space heating, compressor operation, hot water and additional heating has been exercised.

A scheduled periodic hot water increase was observed through completion on 9–10 December 2026. The reported running flag tracked the cycle, the holding period lasted approximately 60 minutes, and no failure was reported. The hold flag remained asserted after completion; it should not be interpreted on its own as proof that a cycle is currently active.

These are field observations from one installation, not certification of every register, firmware version or failure scenario. In particular, status flags do not independently establish microbiological disinfection. A Home Assistant timestamp derived from completion flags is awaiting validation during the next scheduled cycle.

### Validation status

- Previously recorded automated test result: 524 passed, 3 skipped (not rerun for this documentation update).
- Home Assistant simulator and physical hardware monitoring exercised.
- API control rejection, USB filtering and passive watchdog covered by previous validation.
- Long-term reliability, all failure modes and compatibility with other firmware remain unverified.

## Installation

Requirements: Python 3.11 or newer, Linux, a USB A-to-B data cable, and access to the heat pump's service port.

Clone **this fork**, not upstream:

```bash
git clone --branch nibepi-read-only https://github.com/magdogg/nibe-service-usb.git
cd nibe-service-usb
python3 -m venv .venv
.venv/bin/pip install -e .
cp config.example.toml config.local.toml
```

Set the correct serial device in the local configuration. Prefer a stable path under `/dev/serial/by-id/` when available. Ensure the gateway user has serial access via the `dialout` group.

```bash
export NIBE_SERVICE_USB_CONFIG="$PWD/config.local.toml"
.venv/bin/nibe-service-usb check-config
.venv/bin/nibe-service-usb probe
.venv/bin/nibe-service-usb run
```

Never run a probe concurrently with the running gateway. For permanent deployment, see [systemd installation](docs/installation.md), using this fork and its default branch throughout.

## Home Assistant

Install [tumik/ha-nibe-service-usb](https://github.com/tumik/ha-nibe-service-usb). Pair via discovery or manual configuration (TCP port 9477). Retrieve the gateway key locally using the `show-key` command with the same data directory as the running gateway.

Disable pump control entities in Home Assistant. Sensor entities, status and manual refresh remain available.

## Security and deployment

- Local operation with mutual HMAC authentication; application traffic is not encrypted after authentication.
- Restrict TCP access to trusted clients on a restricted local network. Do not expose the gateway directly to the internet.
- Keep the optional unauthenticated debug website disabled unless needed for local troubleshooting; do not expose it to other networks.
- The supplied systemd service uses a dedicated unprivileged user, restricted device access and filesystem sandboxing.
- Keep authentication keys private and review upstream security changes before incorporating them into this fork.
- The read-only boundary applies to the gateway's normal command path, not arbitrary software with access to the serial device.

## Documentation

The inherited [docs/](docs/) and [configuration example](config.example.toml) contain upstream descriptions and legacy control settings. These are retained as reference; active control, RAM access and watchdog-triggered setting changes do not apply to this fork. Do not follow upstream instructions to enable control or access raw memory.

See [CHANGELOG.md](CHANGELOG.md) for inherited release history and the [commit history](https://github.com/magdogg/nibe-service-usb/commits/nibepi-read-only/) for fork-specific changes.

## Credits and license

Original gateway, protocol research and companion integration: [tumik](https://github.com/tumik) and upstream contributors. This fork focuses on strict read-only monitoring.

[MIT license](LICENSE). Not affiliated with or endorsed by NIBE.
