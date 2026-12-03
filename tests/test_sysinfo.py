import re
import unittest

from tiling_terminal import sysinfo
from tiling_terminal.sysinfo import GIB, duration, rows, shorten_cpu


def plain(text):
    return re.sub(r'\x1b\[[0-9;]*m', '', text)


class SysinfoTest(unittest.TestCase):
    def test_shortens_cpu_names(self):
        self.assertEqual(shorten_cpu(' 11th Gen Intel(R) Core(TM) i5-1135G7 @ 2.40GHz'),
                         'Intel Core i5-1135G7')
        self.assertEqual(shorten_cpu('AMD Ryzen 7 5800X 8-Core Processor'), 'AMD Ryzen 7 5800X')

    def test_duration(self):
        self.assertEqual(duration(59), '0m')
        self.assertEqual(duration(3 * 3600 + 5 * 60), '3h 5m')
        self.assertEqual(duration(2 * 86400 + 60), '2d 1m')

    def test_rows_skip_missing_readings(self):
        labels = [label for label, _ in rows(ram=(GIB, 4 * GIB), up=600)]
        self.assertEqual(labels, ['RAM', 'Uptime'])

    def test_rows_read_naturally(self):
        out = dict(rows(temps={'CPU': 57.0}, ram=(3 * GIB, 4 * GIB),
                        disk=('SSD', 80 * GIB, 110 * GIB, 20 * GIB), bat=(42, 'Discharging')))
        self.assertEqual(plain(out['Temp']), 'CPU 57°C')
        self.assertEqual(plain(out['RAM']), '████████░░  75%  3.0 / 4.0 GiB')
        self.assertEqual(plain(out['SSD']), '████████░░  80%  80 / 110 GiB')
        self.assertEqual(plain(out['Battery']), '████░░░░░░  42%  Discharging')

    def test_colour_follows_how_bad_it_is(self):
        self.assertIn(sysinfo.GREEN, sysinfo.temp(45))
        self.assertIn(sysinfo.YELLOW, sysinfo.temp(70))
        self.assertIn(sysinfo.RED, sysinfo.temp(90))
        self.assertIn(sysinfo.RED, dict(rows(bat=(5, '')))['Battery'])

    def test_compact_rows_drop_the_amounts(self):
        out = dict(rows(cpu='Intel Core i5', ram=(3 * GIB, 4 * GIB), bat=(42, 'Discharging'),
                        detail=False))
        self.assertEqual(out['CPU'], 'Intel Core i5')
        self.assertEqual(plain(out['RAM']), '████████░░  75%')
        self.assertEqual(plain(out['Battery']), '████░░░░░░  42%')

    def test_summary_runs_on_this_machine(self):
        values = sysinfo.readings()
        self.assertTrue(sysinfo.summary(values))
        self.assertTrue(sysinfo.summary(values, detail=False))
