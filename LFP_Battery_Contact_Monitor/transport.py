from threading import Event
from time import monotonic
import serial
from PySide6.QtCore import QThread, Signal
from protocol import request, decode


def receive(port, slave, stop, timeout=1.0):
    deadline = monotonic() + timeout
    packet = bytearray()
    size = 6
    while len(packet) < size:
        if stop.is_set():
            raise InterruptedError
        if monotonic() >= deadline:
            raise TimeoutError('TIMEOUT')
        packet.extend(port.read((2 if len(packet) < 2 else size) - len(packet)))
        if len(packet) >= 2 and packet[1] == 0x82:
            size = 5
    return decode(bytes(packet), slave)


class Reader(QThread):
    sample = Signal(str, int, int, int)

    def __init__(self, port, baud, slave, retry):
        super().__init__()
        self.port, self.baud, self.slave, self.retry = port, baud, slave, retry
        self.stop = Event()

    def run(self):
        tx = ok = 0
        query = request(self.slave)
        gap = max(0.002, 39 / self.baud)
        while not self.stop.is_set():
            try:
                with serial.Serial(self.port, self.baud, timeout=.025, write_timeout=.5) as port:
                    if self.stop.wait(gap):
                        return
                    while not self.stop.is_set():
                        started = monotonic()
                        port.reset_input_buffer()
                        if port.write(query) != len(query):
                            raise serial.SerialException('Incomplete write')
                        tx += 1
                        raw = receive(port, self.slave, self.stop)
                        ok += 1
                        self.sample.emit('CONNECTED', raw, tx, ok)
                        self.stop.wait(max(gap, .1 - (monotonic() - started)))
            except InterruptedError:
                if self.stop.is_set():
                    return
                error = 'Port interrupted'
            except (OSError, ValueError) as exc:
                error = str(exc)
            if not self.stop.is_set():
                self.sample.emit(error, -1, tx, ok)
            if not self.retry or self.stop.wait(3):
                break

