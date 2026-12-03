import unittest

from tiling_terminal.cli import parse_args


class CliTest(unittest.TestCase):
    def test_nothing(self):
        self.assertEqual(parse_args([]), (None, None))

    def test_command(self):
        self.assertEqual(parse_args(['-e', 'htop', '-d', '2']), (None, ['htop', '-d', '2']))
        self.assertEqual(parse_args(['--', 'vim', 'x']), (None, ['vim', 'x']))

    def test_command_as_one_string(self):
        self.assertEqual(parse_args(['-e', 'htop -d 2']), (None, ['htop', '-d', '2']))

    def test_working_directory(self):
        self.assertEqual(parse_args(['--working-directory=/tmp']), ('/tmp', None))
        self.assertEqual(parse_args(['--working-directory', '/tmp', '-e', 'ls']), ('/tmp', ['ls']))

    def test_lone_dash_e_runs_the_shell(self):
        self.assertEqual(parse_args(['-e']), (None, None))


if __name__ == '__main__':
    unittest.main()
