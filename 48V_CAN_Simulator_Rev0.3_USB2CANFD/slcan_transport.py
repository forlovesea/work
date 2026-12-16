"""WeAct USB2CANFD V2, Classical CAN via SLCAN serial ASCII."""
import time
import serial
from serial.tools import list_ports

RATES = {'250': b'S5\r', '500': b'S6\r'}
def ports():
    return [p.device for p in list_ports.comports()]

def slcan_frame(ident, data):
    if not 0 <= ident <= 0x7ff or len(data) > 8:
        raise ValueError('Standard CAN ID/DLC range')
    return f't{ident:03X}{len(data):X}{data.hex().upper()}\r'.encode('ascii')

class SLCAN:
    def __init__(self):
        self.port = None
        self.buffer = bytearray()
    @property
    def opened(self):
        return self.port is not None and self.port.is_open
    def open(self, device, baud, rate):
        self.close()
        self.port = serial.Serial(device, baud, timeout=0, write_timeout=.05)
        try:
            self.port.reset_input_buffer()
            for cmd in (b'C\r', RATES[rate], b'O\r'):
                self.write(cmd)
                time.sleep(.06)
                reply = self.port.read_all()
                if b'\x07' in reply and cmd != b'C\r':
                    raise RuntimeError(f'{device}: {cmd!r} rejected: {reply!r}')
                # C can be rejected if already closed. Require positive CR on S/O.
                if cmd != b'C\r' and b'\r' not in reply:
                    raise RuntimeError(f'{device}: {cmd!r} no SLCAN acknowledgement: {reply!r}')
            self.buffer.clear()
        except Exception:
            self.close()
            raise
    def write(self, data):
        if not self.opened: raise RuntimeError('COM port closed')
        if self.port.write(data) != len(data): raise RuntimeError('Partial serial write')
    def send(self, ident, data):
        self.write(slcan_frame(ident, data))
    def poll(self):
        """Return (ID, bytes, error). CR and BEL are adapter responses, not CAN ACK."""
        self.buffer.extend(self.port.read_all())
        out=[]
        while self.buffer:
            # BEL may arrive without CR, including in a partial record.
            cr=self.buffer.find(b'\r'); bel=self.buffer.find(b'\x07')
            if bel>=0 and (cr<0 or bel<cr):
                del self.buffer[:bel+1]; out.append((None,b'', 'SLCAN BEL: adapter rejected operation')); continue
            if cr<0: break
            raw=bytes(self.buffer[:cr]).strip(b'\n'); del self.buffer[:cr+1]
            if raw in (b'',b'z',b'Z'): continue
            if not raw.startswith(b't'): continue  # other frame formats not part of this protocol
            try:
                ident=int(raw[1:4],16); dlc=int(raw[4:5],16)
                if ident>0x7ff or dlc>8 or len(raw) not in (5+2*dlc,9+2*dlc): raise ValueError('ID/DLC/length')
                data=bytes.fromhex(raw[5:5+2*dlc].decode('ascii'))
                if len(data)!=dlc: raise ValueError('DLC')
                out.append((ident,data,None))
            except (ValueError,UnicodeError): out.append((None,raw,'Invalid SLCAN frame'))
        if len(self.buffer)>8192:
            self.buffer.clear(); out.append((None,b'','SLCAN buffer overflow'))
        return out
    def close(self):
        p=self.port; self.port=None; self.buffer.clear()
        if p is not None:
            try:
                if p.is_open: p.write(b'C\r')
            except Exception: pass
            finally:
                try: p.close()
                except Exception: pass
