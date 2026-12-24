"""Windows/macOS environment setup used internally by the Skill (stdlib only)."""


"""
========================================================================================================================
Package
========================================================================================================================
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys


"""
========================================================================================================================
Check Supported Platform
========================================================================================================================
"""
def require_platform(platform = None):

    platform = platform or sys.platform
    if platform not in ('win32', 'darwin'):
        raise ValueError('Only Windows and macOS are supported')
    return platform


"""
========================================================================================================================
Environment Interpreter
========================================================================================================================
"""
def venv_python(root = None, platform = None):

    platform = require_platform(platform)
    return Path(root or SKILL_ROOT) / '.venv' / ('Scripts/python.exe' if platform == 'win32' else 'bin/python')


"""
========================================================================================================================
Prepare Environment
========================================================================================================================
"""
SKILL_ROOT = Path(__file__).resolve().parents[1]


def ensure_environment(root = None, creator = None, runner = subprocess.run, requirements = None):

    # Resolve from this installed Skill, independently of the caller's workspace.
    root = Path(root or SKILL_ROOT).resolve()
    require_platform()
    creator = creator or sys.executable
    runner([creator, '-c', 'import sys; sys.exit(0 if sys.version_info >= (3,11) else 1)'], cwd = root, check = True, shell = False)
    interpreter = venv_python(root)

    # Create Virtual Environment
    if not interpreter.is_file():
        if (root / '.venv').exists():
            raise ValueError('Existing .venv is incomplete or belongs to another OS. Recreate it on this machine; environments are not portable.')
        runner([creator, '-m', 'venv', str(root / '.venv')], cwd = root, check = True, shell = False)
    runner([str(interpreter), '-c', 'import sys; sys.exit(0 if sys.version_info >= (3,11) else 1)'], cwd = root, check = True, shell = False)

    # Dependency Fingerprint
    requirements = Path(requirements) if requirements else root / 'requirements.txt'
    fingerprint = hashlib.sha256(requirements.read_bytes()).hexdigest()
    marker = root / '.venv/faq-requirements.sha256'
    expected = dict(line.strip().split('==', 1) for line in requirements.read_text(encoding = 'utf-8').splitlines() if line.strip() and not line.lstrip().startswith('#'))
    probe = 'import pymupdf,pymupdf4llm,PIL,docx; import sys,json,importlib.metadata as m; e=json.loads(sys.argv[1]); sys.exit(0 if all(m.version(k)==v for k,v in e.items()) else 1)'

    # Check Installed Versions
    ready = False
    matching = marker.is_file() and marker.read_text().strip() == fingerprint
    if matching:
        ready = runner([str(interpreter), '-c', probe, json.dumps(expected)], cwd = root, capture_output = True, shell = False).returncode == 0

    # Install Missing Dependencies
    if not ready:
        marker.unlink(missing_ok=True)
        print('Installing Skill dependencies into .venv ...', flush = True)
        command = [str(interpreter), '-m', 'pip', 'install', '--disable-pip-version-check']
        if matching:
            command.append('--force-reinstall')
        runner(command + ['-r', str(requirements)], cwd = root, check = True, shell = False)
        runner([str(interpreter), '-c', probe, json.dumps(expected)], cwd = root, check = True, shell = False)
        marker.write_text(fingerprint + '\n', encoding = 'ascii')
    return interpreter


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args(argv)
    try:
        print('Environment ready: ' + str(ensure_environment()))
        return 0
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        print(f'ERROR: {error}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
