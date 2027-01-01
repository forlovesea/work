"""No arguments = offline simulator. Hardware writes require explicit test-load confirmation."""
import argparse, asyncio, getpass, math, ipaddress
import logging, re
import kasa
from kasa.exceptions import UnsupportedDeviceError
from kasa import Module, Discover


def summary(exc):
    fields=exc.discovery_result or {}
    scheme=fields.get('mgt_encrypt_schm') or {}
    def clean(value):
        return value if isinstance(value,str) and re.fullmatch(r'[A-Za-z0-9_.() -]{1,48}',value) else 'unknown'
    method=scheme.get('encrypt_type')
    advertised=fields.get('encrypt_type') or []
    if not isinstance(advertised,list):
        advertised=[]
    detail=str(exc)
    reason=next((name for phrase,name in (
        ('Unable to parse discovery','DISCOVERY_FORMAT'),
        ('with no encryption type','NO_SCHEME'),
        ('with encrypt_type','FAMILY_OR_SCHEME'),
        ('Unsupported encryption scheme','PROTOCOL'),
        ('Unsupported device','DEVICE_FAMILY')) if phrase in detail),'UNSUPPORTED')
    return (f"reason={reason} model={clean(fields.get('device_model'))} "
            f"family={clean(fields.get('device_type'))} scheme={clean(method)} "
            f"advertised={','.join(clean(x) for x in advertised[:4]) or 'unknown'} "
            f"version={scheme.get('lv') if type(scheme.get('lv')) is int else 'unknown'} "
            f"https={scheme.get('is_support_https') if type(scheme.get('is_support_https')) is bool else 'unknown'}")

class Mock:
    is_on = False
    @property
    def modules(self):
        return {Module.Energy: self}
    @property
    def current_consumption(self):
        return 45.2 if self.is_on else 0.0
    async def update(self): pass
    async def turn_on(self): self.is_on = True
    async def turn_off(self): self.is_on = False

async def read(device):
    await device.update()
    output = {True:'ON', False:'OFF', None:'UNKNOWN'}[device.is_on]
    meter = device.modules.get(Module.Energy)
    if meter is None:
        return output, None, 'UNSUPPORTED'
    try:
        w = meter.current_consumption
        if type(w) in (int, float) and math.isfinite(w) and w >= 0:
            return output, w, 'VALID'
    except Exception:
        pass
    return output, None, 'UNAVAILABLE'

async def switch(device, target):
    if target not in ('ON','OFF'):
        raise ValueError()
    if isinstance(device, Mock):
        await (device.turn_on() if target == 'ON' else device.turn_off())
    else:
        initial=await read(device)
        if device.model.split('(')[0].strip()!='P110M' or initial[0]=='UNKNOWN':
            raise ValueError()
        if initial[0]!=target:
            await device.protocol.query({'set_device_info':{'device_on':target=='ON'}},retry_count=0)
    result = await read(device)
    if result[0] != target:
        raise RuntimeError('READBACK_MISMATCH')
    return result

async def main():
    logging.disable(logging.CRITICAL)
    parser = argparse.ArgumentParser()
    parser.add_argument('--host', type=ipaddress.IPv4Address)
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument('--test-load', choices=['ON','OFF'])
    mode.add_argument('--diagnose',action='store_true')
    args = parser.parse_args()
    print('python-kasa',kasa.__version__)
    if (args.diagnose or args.test_load) and not args.host:
        parser.error('--host required')
    if not args.host:
        print('SIMULATION')
        d = Mock()
        assert await read(d) == ('OFF',0,'VALID')
        for target, watts in [('ON',45.2),('OFF',0.0)]:
            result = await switch(d,target)
            print(result)
            assert result == (target,watts,'VALID')
        class Broken(Mock):
            current_consumption = None
        assert await read(Broken()) == ('OFF',None,'UNAVAILABLE')
        print('PASS')
        return
    if not any(args.host in ipaddress.ip_network(n) for n in ('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16')):
        raise ValueError()
    if args.diagnose:
        print('DISCOVERY ONLY - no account or output command')
        device=await Discover.discover_single(str(args.host),timeout=4)
        if not device:
            raise ConnectionError()
        try:
            print('DISCOVERY_SUPPORTED - authentication and metering not tested')
        finally:
            await device.disconnect()
        return
    print('stage=discovery')
    d = await Discover.discover_single(str(args.host),username=getpass.getpass('Account: '),password=getpass.getpass('Password: '),timeout=4)
    if d is None:
        raise ConnectionError()
    try:
        print('stage=read')
        initial = await read(d)
        print(d.model, initial)
        if d.model.split('(')[0].strip() != 'P110M':
            raise ValueError()
        if args.test_load:
            if initial[0]=='UNKNOWN' or input('Isolated non-pump test load only. Type TEST '+args.test_load+': ') != 'TEST '+args.test_load:
                return
            print(await asyncio.wait_for(switch(d,args.test_load),10))
        for _ in range(5):
            await asyncio.sleep(2)
            print(await read(d))
    finally:
        await d.disconnect()

if __name__ == '__main__':
    try:
        asyncio.run(main())
    except UnsupportedDeviceError as exc:
        raise SystemExit('UnsupportedDeviceError '+summary(exc)) from None
    except Exception as exc:
        raise SystemExit('UNKNOWN - verify output locally. '+type(exc).__name__) from None
