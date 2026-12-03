"""Command-line arguments, as terminal launchers pass them. No GTK in here.

    tiling-terminal [--working-directory DIR] [-e COMMAND [ARG...]]

`-x` and `--` work like `-e`. Everything after them is the command. A
single argument with spaces (`-e "htop -d 2"`, as some launchers send it)
is split like a shell would.
"""

import shlex


def parse_args(args):
    """Return (working_directory, command) from `args` (without argv[0])."""
    cwd, command = None, None
    i = 0
    while i < len(args):
        arg = args[i]
        if arg in ('-e', '-x', '--execute', '--'):
            command = args[i + 1:] or None
            if command and len(command) == 1 and ' ' in command[0]:
                command = shlex.split(command[0])
            break
        if arg.startswith('--working-directory='):
            cwd = arg.split('=', 1)[1]
        elif arg in ('--working-directory', '-d') and i + 1 < len(args):
            i += 1
            cwd = args[i]
        i += 1
    return cwd, command
