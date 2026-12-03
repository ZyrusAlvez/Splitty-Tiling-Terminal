"""A hardware summary shown beside the logo: temperatures, memory, disk, battery.

Everything is read from /proc and /sys, so nothing extra needs installing.
A reading the machine doesn't have (no battery, no sensors) is left out.
No GTK here, so the formatting can be tested on its own.
"""

import getpass
import glob
import os
import re
import socket

GIB = 1024 ** 3
BAR = 10  # width of a usage bar, in characters

RESET = '\x1b[0m'
BOLD = '\x1b[1m'
LABEL = '\x1b[1;94m'  # bright blue
GREEN, YELLOW, RED, DIM = '\x1b[32m', '\x1b[33m', '\x1b[31m', '\x1b[2m'


def _read(path):
    try:
        with open(path, encoding='utf-8') as f:
            return f.read().strip()
    except OSError:
        return None


def _number(path):
    text = _read(path)
    try:
        return float(text)
    except (TypeError, ValueError):
        return None


# --- readings ---------------------------------------------------------------

def cpu_model():
    for line in (_read('/proc/cpuinfo') or '').splitlines():
        if line.startswith('model name'):
            return shorten_cpu(line.split(':', 1)[1])
    return None


def shorten_cpu(name):
    """'11th Gen Intel(R) Core(TM) i5-1135G7 @ 2.40GHz' -> 'Intel Core i5-1135G7'."""
    name = re.sub(r'\(R\)|\(TM\)|\(tm\)|@.*$|\b\d+(st|nd|rd|th) Gen\b|\bCPU\b|\bProcessor\b'
                  r'|\b\d+-Core\b', '', name)
    return ' '.join(name.split())


def temperatures():
    """{'CPU': 57.0, 'SSD': 38.0, 'GPU': ...} in °C, for the sensors that exist."""
    found = {}
    kinds = {'coretemp': 'CPU', 'k10temp': 'CPU', 'zenpower': 'CPU', 'cpu_thermal': 'CPU',
             'nvme': 'SSD', 'drivetemp': 'Disk', 'amdgpu': 'GPU', 'nouveau': 'GPU'}
    for hwmon in sorted(glob.glob('/sys/class/hwmon/hwmon*')):
        kind = kinds.get(_read(os.path.join(hwmon, 'name')))
        millis = _number(os.path.join(hwmon, 'temp1_input'))
        if kind and millis is not None and kind not in found:
            found[kind] = millis / 1000
    if 'CPU' not in found:
        for zone in sorted(glob.glob('/sys/class/thermal/thermal_zone*')):
            if _read(os.path.join(zone, 'type')) in ('x86_pkg_temp', 'cpu-thermal'):
                millis = _number(os.path.join(zone, 'temp'))
                if millis is not None:
                    found['CPU'] = millis / 1000
                    break
    order = ['CPU', 'GPU', 'SSD', 'Disk']
    return dict(sorted(found.items(), key=lambda item: order.index(item[0])))


def load():
    """1-minute load average as a share of the CPU's threads (0-1)."""
    text = _read('/proc/loadavg')
    if not text:
        return None
    return float(text.split()[0]) / (os.cpu_count() or 1)


def memory():
    """((used, total) RAM, (used, total) swap) in bytes."""
    info = {}
    for line in (_read('/proc/meminfo') or '').splitlines():
        key, _, value = line.partition(':')
        info[key] = int(value.split()[0]) * 1024 if value.split() else 0
    ram = (info['MemTotal'] - info['MemAvailable'], info['MemTotal']) if 'MemAvailable' in info else None
    swap = (info['SwapTotal'] - info['SwapFree'], info['SwapTotal']) if info.get('SwapTotal') else None
    return ram, swap


def root_disk():
    """('SSD' or 'HDD' or 'Disk', used, size, free) in bytes for the drive / lives on.

    `free` leaves out the space only root may use, so used / (used + free) is
    the percentage df shows.
    """
    try:
        st = os.statvfs('/')
    except OSError:
        return None
    used = (st.f_blocks - st.f_bfree) * st.f_frsize
    return disk_kind(), used, st.f_blocks * st.f_frsize, st.f_bavail * st.f_frsize


def disk_kind():
    device = None
    for line in (_read('/proc/mounts') or '').splitlines():
        fields = line.split()
        if len(fields) > 1 and fields[1] == '/':
            device = fields[0]
    if not device or not device.startswith('/dev/'):
        return 'Disk'
    block = os.path.realpath(f'/sys/class/block/{os.path.basename(os.path.realpath(device))}')
    if os.path.exists(os.path.join(block, 'partition')):
        block = os.path.dirname(block)  # a partition's disk is its parent
    rotational = _read(os.path.join(block, 'queue', 'rotational'))
    return {'0': 'SSD', '1': 'HDD'}.get(rotational, 'Disk')


def battery():
    """(percent, status) of the first battery, or None on a desktop."""
    for supply in sorted(glob.glob('/sys/class/power_supply/*')):
        if _read(os.path.join(supply, 'type')) == 'Battery':
            percent = _number(os.path.join(supply, 'capacity'))
            if percent is not None:
                return percent, _read(os.path.join(supply, 'status')) or ''
    return None


def uptime():
    text = _read('/proc/uptime')
    return float(text.split()[0]) if text else None


# --- formatting -------------------------------------------------------------

def _level(fraction, warn, bad):
    return RED if fraction >= bad else YELLOW if fraction >= warn else GREEN


def bar(fraction, color):
    filled = round(min(max(fraction, 0), 1) * BAR)
    return f'{color}{"█" * filled}{DIM}{"░" * (BAR - filled)}{RESET}'


def gauge(fraction, detail='', warn=0.6, bad=0.85):
    color = _level(fraction, warn, bad)
    return f'{bar(fraction, color)} {color}{round(fraction * 100):>3}%{RESET}  {detail}'.rstrip()


def temp(celsius):
    return f'{_level(celsius, 60, 80)}{round(celsius)}°C{RESET}'


def duration(seconds):
    minutes = int(seconds // 60)
    days, minutes = divmod(minutes, 24 * 60)
    hours, minutes = divmod(minutes, 60)
    parts = [f'{days}d'] * bool(days) + [f'{hours}h'] * bool(hours) + [f'{minutes}m']
    return ' '.join(parts)


def gib(used, total):
    return f'{used / GIB:.1f} / {total / GIB:.1f} GiB'


def rows(cpu=None, temps=None, cpu_load=None, ram=None, swap=None, disk=None, bat=None,
         up=None, detail=True):
    """(label, value) pairs for the readings that exist.

    Without `detail`, the amounts after each bar are left out, for narrow panes.
    """
    def more(text):
        return text if detail else ''

    out = []
    if cpu:
        out.append(('CPU', cpu + more(f' · {os.cpu_count()} threads')))
    if temps:
        out.append(('Temp', '  '.join(f'{name} {temp(c)}' for name, c in temps.items())))
    if cpu_load is not None:
        out.append(('Load', gauge(cpu_load, warn=0.5, bad=0.9)))
    if ram:
        out.append(('RAM', gauge(ram[0] / ram[1], more(gib(*ram)))))
    if swap:
        out.append(('Swap', gauge(swap[0] / swap[1], more(gib(*swap)))))
    if disk:
        kind, used, size, free = disk
        out.append((kind, gauge(used / (used + free),
                                more(f'{used / GIB:.0f} / {size / GIB:.0f} GiB'))))
    if bat:
        percent, status = bat
        # Low charge is the bad end, so the colour runs the other way.
        color = _level(1 - percent / 100, 0.6, 0.85)
        out.append(('Battery', f'{bar(percent / 100, color)} {color}{round(percent):>3}%{RESET}'
                               f'  {more(status)}'.rstrip()))
    if up is not None:
        out.append(('Uptime', duration(up)))
    return out


def readings():
    """Everything rows() shows, read from this machine now."""
    ram, swap = memory()
    return dict(cpu=cpu_model(), temps=temperatures(), cpu_load=load(), ram=ram, swap=swap,
                disk=root_disk(), bat=battery(), up=uptime())


def summary(values, detail=True):
    """A header, then a line per reading in `values` (from readings())."""
    header = f'{getpass.getuser()}@{socket.gethostname()}'
    lines = [BOLD + header + RESET, DIM + '─' * max(len(header), 20) + RESET]
    for label, value in rows(**values, detail=detail):
        lines.append(f'{LABEL}{label:<8}{RESET}{value}')
    return lines
