# JBL Quantum 910 voice prompt volume

The JBL Quantum 910 plays its voice prompts, such as the low battery warning, at full volume, and QuantumENGINE has no option to change that. This tool lowers or mutes them **without modifying the firmware**.

> **Unofficial.** Not affiliated with JBL, Harman or Airoha. It writes a setting to the headset; use it at your own risk.

![Q910Voice window with the slider at 20%](docs/screenshot.png)

## App

Download **Q910Voice.exe** from the [latest release](https://github.com/luizete/jbl-quantum-910-voice-volume/releases/latest) and run it. There is nothing to install: it only uses the .NET Framework 4 that ships with Windows 10 and 11.

1. Turn the headset on and connect it through its USB dongle.
2. Move the slider. The new volume is saved to the headset when you release it.
3. To go back to the factory setting, move the slider to 100%.

The file is not digitally signed, so Windows SmartScreen may show a warning. You can also [build it yourself](#building-the-app).

**At 0%, expect no audible low battery warning**, so the headset may turn off without notice. Keep an eye on the battery level in QuantumENGINE, or use a low volume instead.

## Python script

`q910_voice.py` does the same from the command line. It needs Windows and Python 3, with no extra packages.

```powershell
python q910_voice.py status     # show the current volume
python q910_voice.py 25         # any volume from 0 to 100
python q910_voice.py low        # 39%, the lowest audible level in the original table
python q910_voice.py mute       # 0%
python q910_voice.py restore    # restore the original value (100%)
```

Add `--dry-run` to see what would be written without writing it.

## Building the app

The source is a single C# file, and the compiler is already part of Windows, so you do not need Visual Studio or an SDK:

```powershell
git clone https://github.com/luizete/jbl-quantum-910-voice-volume
cd jbl-quantum-910-voice-volume
.\gui\build.cmd
```

This creates `Q910Voice.exe` in the project folder.

| File | Purpose |
|---|---|
| `gui/Q910Voice.cs` | App source: window and headset communication |
| `gui/app.manifest` | Visual styles, high DPI, no administrator rights |
| `gui/build.cmd` | Runs `csc.exe` from the .NET Framework 4 folder |

## Test results

| | |
|---|---|
| Headset | JBL Quantum 910 Wireless (USB `0ECB:2088`), one unit |
| Firmware | 3.3.0 |
| 39% (`low`) | Works. Takes effect immediately and persists after a power cycle |
| 0% (`mute`) | Works |
| Other volumes | Saved and read back correctly at 20%; not judged by ear |
| Affected sounds | All voice prompts, plus the power on and power off sounds |
| Not tested | Bluetooth connection, other firmware versions, 910P and 910X |

If the setting is not in the expected format, neither tool writes anything.

## How it works

The headset uses an Airoha AB1568 chip and stores its settings in keys called NVKEYs. Key `0xF23E` holds the voice prompt volume:

```
10 0f 0f 00 | 00 27 2c 31 36 3b 41 44 48 4c 50 54 57 5a 5d 64
header      | 16 levels, from 0% to 100%
```

The headset ships at level 15, which is 100%. To change the volume, the tools set every level above the first to the chosen percentage. At 100% they write the original table back.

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
