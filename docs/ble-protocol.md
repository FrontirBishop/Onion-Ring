# Onion Ring Bluetooth protocol, version 1

One definition shared by the firmware, the simulated ring and the app. The
reference implementation is `protocol/onion_proto.py`; its tests are the
conformance suite. All multi-byte fields are little-endian.

## Services

| Service | UUID | Purpose |
| --- | --- | --- |
| Heart Rate (standard) | 0x180D | any fitness app or watch can read heart rate without our app |
| Battery (standard) | 0x180F | battery level |
| Device Information (standard) | 0x180A | model, firmware and hardware revision |
| Human Interface Device (standard) | 0x1812 | controller mode: consumer control and keyboard reports |
| SMP (MCUmgr) | 8D53DC1D-1DB7-4CD3-868B-8A527460AA84 | firmware update |
| Onion Ring | 0A1F0001-6F6E-696F-6E72-696E67763200 | everything below |

## Onion Ring service characteristics

| Characteristic | UUID suffix | Properties | Content |
| --- | --- | --- | --- |
| Control | 0A1F0002 | write, indicate | command in, response out |
| Live | 0A1F0003 | notify | live frames while a stream is enabled |
| Sync | 0A1F0004 | notify | stored minute records and events |
| Status | 0A1F0005 | read, notify | 8-byte status block |

## Security

- Every Onion Ring characteristic, the HID service and the SMP update service
  require an encrypted link with a bonded peer (LE Secure Connections).
  Unbonded reads and writes are rejected.
- The ring has no display or button, so pairing is Just Works. To limit that,
  the ring accepts a new bond only while it sits on the dock, or for 30 seconds
  after a triple tap. At all other times it advertises to bonded peers only.
- The standard Heart Rate and Battery services follow the same rule.
- At most four bonds are stored. Removing a bond needs the ring on the dock.
- Firmware images are signed; the first-stage bootloader is immutable and
  fixes radio power and charge limits. Updates are refused below 30% charge
  unless the ring is on the dock.

## Frame

Every notification on Live or Sync carries one frame:

| Offset | Size | Field |
| --- | --- | --- |
| 0 | 1 | type |
| 1 | 1 | sequence number, wraps at 256, per characteristic |
| 2 | 6 | timestamp of the first sample, Unix time in milliseconds, 48 bits |
| 8 | n | payload |

A frame fits one ATT notification at MTU 247, so the payload is at most 236 bytes.
Before SET_TIME is received the ring counts from zero, and the app discards or
re-bases those frames.

## Live frame types

| Type | Name | Payload |
| --- | --- | --- |
| 0x01 | PPG | channel u8 (0 green, 1 red, 2 IR), sample rate Hz u8, count u8, then count x int24 |
| 0x02 | ECG | sample rate Hz u16, count u8, then count x int16, 1 LSB = 1 uV |
| 0x03 | ACCEL | sample rate Hz u8, count u8, then count x (x, y, z int16), 1 LSB = 1 mg |
| 0x04 | TEMP | skin int16, shell int16, 1 LSB = 0.01 C |
| 0x05 | EDA | count u8, then count x u16, 1 LSB = 0.01 uS |
| 0x06 | BEAT | heart rate u8 bpm, inter-beat interval u16 ms, quality u8 (0-100) |
| 0x07 | GESTURE | gesture id u8 (1 squeeze, 2 double squeeze, 3 tap, 4 double tap, 5 twist left, 6 twist right), confidence u8 |

## Sync frame types

| Type | Name | Payload |
| --- | --- | --- |
| 0x20 | MINUTE | count u8, then count x 12-byte minute record |
| 0x21 | EVENT | epoch u32, event id u8, value i16 |
| 0x2F | END | records sent u16, CRC-16/CCITT of all record bytes sent u16 |

Minute record:

| Offset | Size | Field |
| --- | --- | --- |
| 0 | 4 | Unix time of the minute start |
| 4 | 1 | mean heart rate, bpm, 0 = no valid data |
| 5 | 1 | RMSSD, ms, saturates at 255 |
| 6 | 1 | SpO2, percent, 0 = not measured |
| 7 | 2 | skin temperature, 0.01 C, int16; -32768 = no reading (sensor not answering) |
| 9 | 2 | steps in the minute |
| 11 | 1 | flags: bit 0 worn, bit 1 asleep, bit 2 moving, bit 3 charging |

## Control commands

Request: opcode u8, then arguments. Response (indication): opcode u8, status u8 (0 ok), then data.

| Opcode | Name | Arguments | Response data |
| --- | --- | --- | --- |
| 0x01 | GET_INFO | none | protocol version u8, capability bits u32, health u8 (bit set = part not answering: 0 optical front end, 1 accelerometer, 2 skin temperature, 3 shell temperature, 4 PMIC) |
| 0x02 | SET_TIME | Unix time u32 | none |
| 0x10 | STREAM | stream bits u8 (bit 0 PPG, 1 ECG, 2 accel, 3 temp, 4 EDA, 5 beats, 6 gestures), duration s u16 (0 = stop) | none |
| 0x20 | SYNC | from Unix time u32 | none; records follow on Sync, ending with END |
| 0x21 | SYNC_ACK | up to Unix time u32 | none; ring may free records up to that time |
| 0x30 | SET_PROFILE | 0 every beat, 1 balanced, 2 endurance | none |
| 0x40 | HALO | pattern u8, red u8, green u8, blue u8, duration ms u16 | none |
| 0x41 | HAPTIC | pattern u8, strength u8 | none |
| 0x50 | CONTROLLER | 0 off, 1 on | none |

## Status block

| Offset | Size | Field |
| --- | --- | --- |
| 0 | 1 | battery percent |
| 1 | 1 | flags: bit 0 worn, 1 charging, 2 controller mode, 3 streaming |
| 2 | 1 | profile |
| 3 | 1 | last error |
| 4 | 4 | stored minute records not yet acknowledged |
