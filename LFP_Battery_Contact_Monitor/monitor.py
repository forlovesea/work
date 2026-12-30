import csv
from datetime import datetime

STATES = {
    '110': 'NORMAL',
    '010': 'CHARGE PROTECTION',
    '100': 'DISCHARGE PROTECTION',
    '111': 'BATTERY FAULT',
    '011': 'CHARGE PROTECTION + BATTERY FAULT',
    '101': 'DISCHARGE PROTECTION + BATTERY FAULT',
    '001': 'CHARGE + DISCHARGE PROTECTION + BATTERY FAULT',
    '000': 'ALL OPEN — 전원 OFF / 절전 / 미확인 가능',
}
FIELDS = 'sequence timestamp source channel previous_state current_state raw_value event_type alarm duration_ms quality'.split()


CHANNELS = ('충전', '방전', '배터리')


def indicator(value, i):
    if value not in STATES or value == '000':
        return '미확인'
    if value[i] == '110'[i]:
        return '정상'
    return '장애(Fault)' if i == 2 else '보호(차단)'


def summary(value):
    if value == '000':
        return STATES[value]
    return ' + '.join(f'{name} {indicator(value, i)}'
                      for i, name in enumerate(CHANNELS)
                      if indicator(value, i) != '정상') or '정상'


class Monitor:
    def __init__(self):
        self.rows = []
        self.last = (None, 'DISCONNECTED')

    def update(self, source, value, raw=None):
        old_source, old = self.last
        if self.last == (source, value):
            return
        self.last = source, value
        if source is None:
            source = old_source
        stamp = datetime.now().isoformat(' ', timespec='milliseconds')
        valid = value in STATES
        continuous = source == old_source and old in STATES

        def record(channel, before, after, event, detail):
            self.rows.append((len(self.rows)+1, stamp, source, channel, before,
                              after, raw if raw is not None else '', event, detail, '', 'VALID' if valid else 'UNKNOWN'))

        if not valid:
            event = 'SESSION_END' if value == 'DISCONNECTED' else 'COMM_ERROR'
            if value == 'CONNECTING':
                event = 'CONNECTING'
            record('COMM', 'UNKNOWN', 'UNKNOWN', event, value)
            return
        for i, bit in enumerate(value):
            if continuous and old[i] == bit and indicator(old, i) == indicator(value, i):
                continue
            detail = f'{CHANNELS[i]} {indicator(value, i)}'
            if continuous and indicator(old, i) not in ('정상', '미확인') and indicator(value, i) == '정상':
                detail = f'{CHANNELS[i]} {indicator(old, i)} 해제'
            event = 'CONTACT_CHANGED' if continuous else 'INITIAL'
            if continuous and old[i] == bit:
                event = 'STATE_CHANGED'
            label = {'0': 'OPEN', '1': 'CLOSE'}
            record(f'접점 {i+1}', label[old[i]] if continuous else 'UNKNOWN',
                   label[bit], event, detail)
        record('SYSTEM', 'UNKNOWN', 'UNKNOWN', 'STATE_CHANGED' if continuous else 'INITIAL', summary(value))


def export(path, rows):
    with open(path, 'w', newline='', encoding='utf-8-sig') as stream:
        writer = csv.writer(stream)
        writer.writerow(FIELDS)
        writer.writerows(rows)

