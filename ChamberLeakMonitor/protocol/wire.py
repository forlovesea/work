import binascii, json, re

def encode(data):
    payload=json.dumps(data,separators=(',',':'),allow_nan=False).replace('@',r'\u0040').encode()
    packet=b'@'+payload+b'*%04X\r\n'%binascii.crc_hqx(payload,65535)
    if len(packet)>512:
        raise ValueError('oversize')
    return packet

def decode(packet):
    match=re.fullmatch(rb'@([^\r\n]+)\*([A-F0-9]{4})\r\n',packet)
    if len(packet)>512 or not match or binascii.crc_hqx(match[1],65535)!=int(match[2],16):
        raise ValueError('frame')
    return json.loads(match[1].decode())

class Receiver:
    def __init__(self):
        self.buf=bytearray()
        self.errors=0
    def feed(self,chunk):
        for c in chunk:
            if c==64:
                self.buf.clear()
            if self.buf or c==64:
                self.buf.append(c)
                if c==10 or len(self.buf)>512:
                    try:
                        yield decode(bytes(self.buf))
                    except ValueError:
                        self.errors+=1
                    self.buf.clear()
