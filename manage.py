#!/usr/bin/env python
"""Django's command-line utility for administrative tasks."""
import os
import subprocess
import sys
from pathlib import Path


def use_project_venv_if_available():
    """Re-run manage.py with the project venv when called by global Python."""
    if os.environ.get('CEBMS_SKIP_VENV_REEXEC'):
        return

    project_root = Path(__file__).resolve().parent
    venv_python = (project_root / '..' / '..' / 'venv' / 'Scripts' / 'python.exe').resolve()
    current_python = Path(sys.executable).resolve()

    if venv_python.exists() and current_python != venv_python:
        child_env = os.environ.copy()
        child_env['CEBMS_SKIP_VENV_REEXEC'] = '1'
        completed = subprocess.run([str(venv_python), *sys.argv], env=child_env)
        raise SystemExit(completed.returncode)


def main():
    """Run administrative tasks."""
    use_project_venv_if_available()
    os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'myproject.settings')
    try:
        from django.core.management import execute_from_command_line
    except ImportError as exc:
        raise ImportError(
            "Couldn't import Django. Are you sure it's installed and "
            "available on your PYTHONPATH environment variable? Did you "
            "forget to activate a virtual environment?"
        ) from exc
    execute_from_command_line(sys.argv)


if __name__ == '__main__':
    main()
