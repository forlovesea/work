"""Read-only Modbus RTU. DI1 occupies the least significant bit."""
def frame(payload):
    crc = 0xffff
    for byte in payload:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ (0xa001 if crc & 1 else 0)
    return payload + crc.to_bytes(2, 'little')


def request(slave=1):
    if not 1 <= slave <= 247:
        raise ValueError("Slave ID")
    return frame(bytes([slave, 2, 0, 0, 0, 8]))


def decode(packet, slave=1):
    if len(packet) not in (5, 6):
        raise ValueError("Length")
    if frame(packet[:-2]) != packet:
        raise ValueError("CRC")
    if packet[0] != slave:
        raise ValueError("Slave ID")
    if packet[1] == 0x82 and len(packet) == 5:
        raise ValueError(f"Modbus exception {packet[2]}")
    if packet[1] != 2 or len(packet) != 6 or packet[2] != 1:
        raise ValueError("Function or byte count")
    return packet[3]


def normalize(raw, invert=(False, False, False)):
    if len(invert) != 3 or not 0 <= raw <= 255:
        raise ValueError("Invalid input")
    return ''.join(str(((raw >> i) & 1) ^ int(flag)) for i, flag in enumerate(invert))

