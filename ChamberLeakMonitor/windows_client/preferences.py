"""Per-Windows-user encrypted settings. Phone passwords are one-way verifiers."""
import ctypes as c
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import tempfile


class Blob(c.Structure):
    _fields_=[('size',c.c_uint32),('data',c.c_void_p)]


def protect(data,decode=False):
    buf=c.create_string_buffer(data)
    source=Blob(len(data),c.addressof(buf))
    out=Blob()
    api=c.WinDLL('crypt32',use_last_error=True)
    fn=api.CryptUnprotectData if decode else api.CryptProtectData
    if not fn(c.byref(source),None,None,None,None,1,c.byref(out)):
        raise c.WinError(c.get_last_error())
    try:
        return c.string_at(out.data,out.size)
    finally:
        c.windll.kernel32.LocalFree(c.c_void_p(out.data))


def derive(password,salt):
    return hashlib.pbkdf2_hmac('sha256',password.encode(),bytes.fromhex(salt),600000).hex()


def account(name,password):
    if not re.fullmatch('[a-zA-Z0-9_.-]{1,32}',name):
        raise ValueError('ID는 영문, 숫자, 점, 밑줄, 하이픈 1~32자입니다.')
    if not 8<=len(password)<=128 or not password.strip():
        raise ValueError('암호는 8~128자로 입력하세요.')
    salt=secrets.token_hex(16)
    return dict(name=name,salt=salt,check=derive(password,salt))


class Settings:
    def __init__(self,path=None):
        self.path=path or Path(os.environ['LOCALAPPDATA'])/'ChamberLeakMonitor'/'settings.dat'
        self.data={'devices':{},'accounts':{}}
        if self.path.exists():
            self.data=json.loads(protect(self.path.read_bytes(),True))
            if not all(isinstance(self.data.get(k),dict) for k in ('devices','accounts')):
                raise ValueError('settings')

    def save(self,**changes):
        data={**self.data,**changes}
        payload=protect(json.dumps(data).encode())
        self.path.parent.mkdir(parents=True,exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=self.path.parent,delete=False) as f:
            tmp=Path(f.name)
            f.write(payload)
        try:
            os.replace(tmp,self.path)
            self.data=data
        finally:
            tmp.unlink(missing_ok=True)

    def update(self,slot,name=None,password=None,before_save=None,email=None):
        rows=self.data['accounts'].copy()
        if name is None:
            if rows.get(slot,{}).get('relay_codes'):
                raise ValueError('등록 코드 탭에서 기존 개인 등록을 먼저 취소하세요.')
            rows.pop(slot,None)
        else:
            if any(k!=slot and v['name'].casefold()==name.casefold() for k,v in rows.items()):
                raise ValueError('이미 등록된 ID입니다.')
            old=rows.get(slot,{})
            row=old.copy() if not password and old.get('name')==name and email is not None else account(name,password)
            if old.get('relay_codes') and not row.get('relay_codes'):
                raise ValueError('등록 코드 탭에서 기존 개인 등록을 먼저 취소하세요.')
            if email:
                from .invitations import address
                row['email']=address(email)
            elif email is not None:row.pop('email',None)
            rows[slot]=row
        if before_save:before_save()
        self.save(accounts=rows)
