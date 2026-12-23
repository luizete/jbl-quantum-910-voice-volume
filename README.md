# JBL Quantum 910 voice prompt volume

The JBL Quantum 910 plays its voice prompts, such as the low battery warning, at full volume, and QuantumENGINE has no option to change that. This tool lowers or mutes them **without modifying the firmware**.

> **Unofficial.** Not affiliated with JBL, Harman or Airoha. It writes a setting to the headset; use it at your own risk.

## Usage

You need Windows, Python 3, and the headset turned on and connected through its USB dongle. There is nothing else to install.

```powershell
python q910_voz.py status       # show the current value
python q910_voz.py baixo        # low: prompts at 39%
python q910_voz.py mudo         # mute: prompts at 0%
python q910_voz.py restaurar    # restore the original value (100%)
```

The command names and messages are in Portuguese. Add `--simular` to see what would be written without writing it.

**With `mudo`, expect no audible low battery warning**, so the headset may turn off without notice. Keep an eye on the battery level in QuantumENGINE, or use `baixo` instead.

## Test results

| | |
|---|---|
| Headset | JBL Quantum 910 Wireless (USB `0ECB:2088`), one unit |
| Firmware | 3.3.0 |
| `baixo` | Works. Takes effect immediately and persists after a power cycle |
| `mudo` | Works |
| Affected sounds | All voice prompts, plus the power on and power off sounds |
| Not tested | Bluetooth connection, other firmware versions, 910P and 910X |

If the current value is not one the tool knows, it writes nothing.

## How it works

The headset uses an Airoha AB1568 chip and stores its settings in keys called NVKEYs. Key `0xF23E` holds the voice prompt volume:

```
10 0f 0f 00 | 00 27 2c 31 36 3b 41 44 48 4c 50 54 57 5a 5d 64
header      | 16 levels, from 0% to 100%
```

The headset ships at level 15, which is 100%. `baixo` replaces every audible level with `0x27` (39%), the lowest one in the original table. `mudo` sets all levels to zero.

### Protocol

- HID collection with usage page `0xFF13`.
- Requests go out in output report `0x06`, 62 bytes long: `06 <length> <target> 05 5A <length LE16> <command LE16> <data>`.
- Target `0x80` is the headset and `0x00` is the dongle.
- Responses have to be polled with `HidD_GetInputReport` on report `0x07`. In testing, `ReadFile` returned nothing.
- Read an NVKEY: command `0x0A0C`, data `<key LE16> <max length LE16>`.
- Write an NVKEY: command `0x0A01`, data `<key LE16> <value>`.

### What did not work on the 910

- Feature reports `0x6D`/`0x6E` ("voice prompt state"): the dongle does not declare them.
- `0x2C83` module 9, the voice prompt command in Airoha's library: no response.
- `0x0901` module 1, used on the AKG N9: no response.
- `0x2C83` module 6: this is the microphone sidetone level, not the voice prompts.

## Credits

- [Q910VPC](https://github.com/DeBoogie/Q910VPC) by DeBoogie (no longer available), which showed this was possible
- [AB1562E-depumping](https://github.com/YangZhengCQ/AB1562E-depumping), [JBL-Headphones-Linux](https://github.com/Wayn-Git/JBL-Headphones-Linux) and [akg-n9-control](https://github.com/Yared98/akg-n9-control), for documenting the RACE protocol

Built with help from Claude Code.
