# Philips BLE Remote for Home Assistant

A Home Assistant custom integration for the **Philips Hue Smart Dimmer Switch–style Bluetooth remote** (BLE manufacturer ID `1559`). It listens passively to the remote's Bluetooth advertisements — no pairing, no hub, no bridge.

## Features

- **Event entity** that fires on every button press (`on`, `off`, `brightness_up`, `brightness_down`, `button_1`–`button_4`), plus optional double press detection (`<button>_double`).
- **An event entity for each button**, with Home Assistant's standard event types, for its own *Button pressed* trigger.
- **Battery sensor** (diagnostic), updated on the first press after a rest and restored across restarts.
- Repeated, late and replayed advertisements are dropped using the remote's press counter, and other Philips devices are ignored.
- A **blueprint** to work lights, with hold to dim.
- Setup by **auto-discovery**, by **pressing a button** to detect the remote, or by **entering the Bluetooth address**.
- Local push, no cloud.

## Requirements

- Home Assistant 2025.x or newer (uses `AddConfigEntryEntitiesCallback` and `runtime_data`).
- A working Bluetooth adapter or [ESPHome Bluetooth proxy](https://esphome.io/components/bluetooth_proxy.html) in range of the remote. The Home Assistant `bluetooth` integration must be set up.

## Installation

### HACS (custom repository)

1. In HACS, open the three-dot menu → **Custom repositories**.
2. Add `https://github.com/Muji86/philips-smart-dimmer-switch` with category **Integration**.
3. Install **Philips BLE Remote** and restart Home Assistant.

### Manual

1. Copy `custom_components/philips_ble_remote` into your Home Assistant `config/custom_components/` directory.
2. Restart Home Assistant.

## Setup

Go to **Settings → Devices & services → Add integration → Philips BLE Remote**, or accept the discovery notification if the remote has already been seen. Then choose:

- **Press a button on the remote to detect it** – press any button within 60 seconds; the integration finds the remote and asks you to confirm.
- **Enter its Bluetooth address** – e.g. `98:77:D5:50:D1:AC`.

Each remote is added as its own device.

## Entities

| Entity | Type | Notes |
|---|---|---|
| Button | `event` | Event types: `on`, `off`, `brightness_up`, `brightness_down`, `button_1`–`button_4`, `unknown`, and the `_double` variants (e.g. `on_double`) for buttons with double press enabled. Attributes include the raw `button` code and `press_type`. |
| On, Off, Brightness up, Brightness down, Button 1–4 | `event` | One for each button. Event types: `single_press`, and `multi_press` with a `press_count` of 2 if double press is enabled for that button. |
| Battery | `sensor` | Percent, diagnostic. The level reads lower for a while after each press, so it is taken from the first press after a minute without any. |

### Holding a button

The remote repeats *brightness up* and *brightness down* about three times a second for as long as they're held, and doesn't say when they're released. Each repeat is reported as one more press, so an automation that changes the brightness by a step on each press also dims smoothly while the button is held.

## Double press (optional)

Off by default, and set per button. Go to **Settings → Devices & services → Philips BLE Remote → Configure**, tick **Double press** for the buttons you want, and set the **Double press delay** (0.1–2 seconds, default 0.5).

For a ticked button, pressing it twice within the delay fires a single `<button>_double` event (e.g. `on_double`) instead of two `on` events. To tell the two apart, each press of that button is held for the delay to see whether a second one follows, so **its single presses are delayed by that long**. Buttons that aren't ticked are reported instantly, and pressing any other button releases a held press immediately.

## Blueprint

[`lights.yaml`](blueprints/automation/philips_ble_remote/lights.yaml) works lights with the remote: on, off, brighter and dimmer by a step or by holding the button, and buttons 1–4 for whatever you choose. Import it in **Settings → Automations & scenes → Blueprints → Import blueprint**, or copy it to the same path in your `config` folder.

If the remote is also linked to the lights in the WiZ app, both will act on each press.

## Automation examples

With Home Assistant 2026.12 or newer, use the *Button pressed* trigger with the entity of one button:

```yaml
automation:
  - alias: "Remote – button 1"
    triggers:
      - trigger: button.pressed
        target:
          entity_id: event.philips_remote_button_1
        options:
          press_count: 1
    actions:
      - action: scene.turn_on
        target:
          entity_id: scene.reading
```

Or use the entity for the whole remote (replace the entity ID with yours):

```yaml
automation:
  - alias: "Remote – brightness up"
    triggers:
      - trigger: state
        entity_id: event.philips_remote_button
        attributes:
          event_type: brightness_up
    actions:
      - action: light.turn_on
        target:
          entity_id: light.living_room
        data:
          brightness_step_pct: 10
```

Or use a UI trigger: **Entity → State** on the event entity and filter on the `event_type` attribute.

## How it works

The remote broadcasts button presses as BLE manufacturer data (ID `1559`):

| Byte | Meaning |
|---|---|
| 0 | Frame type, `0x40` |
| 1–6 | The remote's Bluetooth address |
| 11–14 | Press counter (increments each press; used to drop repeats). Only byte 11 has been seen to change |
| 16 | Button code |
| 17 | Press type |
| 18 | Battery (%) |

A press is accepted if the address matches the sender's and the counter has gone up. If a new battery starts the counter again, the first two presses are ignored.

> **Don't use the remote for locks, garage doors or alarms.** The integration can't tell a real press from a well-made forgery by somebody within Bluetooth range.

Button codes: `0x01` on, `0x02` off, `0x08` brightness down, `0x09` brightness up, `0x10`–`0x13` buttons 1–4.

## Troubleshooting

- **Remote not detected:** make sure it is within range of a Bluetooth adapter or proxy, and that Bluetooth is working in Home Assistant (**Settings → Devices & services → Bluetooth**).
- **Presses missed:** passive scanning can drop packets at the edge of range; add a Bluetooth proxy closer to the remote.
- **Unknown button:** the press is reported as `unknown` with its raw code in the `button` attribute — please open an issue with that value.
- Enable debug logging:
  ```yaml
  logger:
    logs:
      custom_components.philips_ble_remote: debug
  ```

## Development

```bash
uv venv --python 3.14
uv pip install -r requirements_test.txt
.venv/bin/pytest
```

## License

MIT
