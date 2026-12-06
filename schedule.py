"""Eastern-time due checks and an opt-in macOS launchd installer."""
import argparse
from contextlib import ExitStack
from datetime import date, datetime
import os
from pathlib import Path
import plistlib
import subprocess
import sys
from zoneinfo import ZoneInfo

from news_state import atomic_write, file_lock, locked_state, write_json

LABEL = 'com.maxchu.si212-news'
EASTERN = ZoneInfo('America/New_York')
RUNTIME_FILES = ('news_digest.py', 'news_assess.py', 'news_sources.py', 'news_state.py',
                 'schedule.py', 'watchlist.py', 'config.json', 'assessment.schema.json',
                 'skills/assess-news/SKILL.md')
STATE_ENTRIES = ('history.json', 'watchlist.json', 'failures.jsonl',
                 'scheduler.log', 'scheduler-error.log', 'failed-examples')


def due(now: datetime, successful_dates) -> bool:
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError('now must include a timezone')
    eastern = now.astimezone(EASTERN)
    return eastern.hour >= 9 and eastern.date().isoformat() not in successful_dates


def runtime_dir() -> Path:
    return (Path.home() / 'Library/Application Support/SI212News/runtime').resolve()


def _copy_missing(source, destination, relative):
    original = source / relative
    if original.is_symlink():
        return
    entries = original.rglob('*') if original.is_dir() else (original,)
    for entry in entries:
        target = destination / entry.relative_to(source)
        if (entry.is_file() and entry.resolve() == entry
                and target.resolve() == target and not target.exists()):
            atomic_write(target, entry.read_bytes())


def _matches_partial_run(source_run, target_run):
    if not target_run.is_dir() or target_run.resolve() != target_run:
        return False
    for entry in target_run.rglob('*'):
        if entry.is_symlink():
            return False
        if entry.is_dir():
            continue
        original = source_run / entry.relative_to(target_run)
        # An interrupted atomic write can leave a hidden temporary file.
        if not original.exists() and entry.name.startswith('.'):
            basename, _, suffix = entry.name[1:].rpartition('.')
            if basename and suffix and original.with_name(basename).is_file():
                continue
        if (not entry.is_file() or not original.is_file() or original.resolve() != original
                or entry.read_bytes() != original.read_bytes()):
            return False
    return True


def _migrate_data(source, destination):
    for entry in STATE_ENTRIES:
        _copy_missing(source, destination, entry)

    days = {path.name for path in (source / 'runs').glob('????-??-??')}
    days.update(path.stem for path in (source / 'digests').glob('????-??-??.md'))
    for day in sorted(days):
        try:
            date.fromisoformat(day)
        except ValueError:
            continue
        run = Path('runs') / day
        digest = Path('digests') / (day + '.md')
        target_run, target_digest = destination / run, destination / digest
        marker = destination / ('.migrating-' + day)
        owned = (marker.is_file() and not marker.is_symlink()
                 and marker.read_bytes() == os.fsencode(source))
        has_run = target_run.exists() or target_run.is_symlink()
        has_digest = target_digest.exists() or target_digest.is_symlink()
        # Resume only our own copy while its existing records still match the source.
        if has_digest or (has_run and not (owned and _matches_partial_run(source / run, target_run))):
            if not (target_digest.is_file() and (target_run / 'output.json').is_file()):
                print('Skipped migration for ' + day + ' because the runtime has a partial run. '
                      'The source files remain in the original data directory.', file=sys.stderr)
            if owned:
                marker.unlink()
            continue
        if not owned:
            atomic_write(marker, os.fsencode(source))
        _copy_missing(source, destination, run)
        # The digest is the publication marker. Copy it after the run records.
        _copy_missing(source, destination, digest)
        marker.unlink()


def prepare_runtime(project: Path, runtime=None) -> Path:
    project = Path(project).resolve()
    runtime = runtime_dir() if runtime is None else Path(runtime).resolve()
    if runtime.is_relative_to(project) or project.is_relative_to(runtime):
        raise ValueError('The schedule runtime must be outside the source project.')
    programs = {name: (project / name).read_bytes() for name in RUNTIME_FILES}
    data = runtime / 'data'
    with locked_state(project, 'run.lock') as old_data, ExitStack() as locks:
        locks.enter_context(file_lock(old_data / 'watchlist.lock'))
        if old_data != data:
            locks.enter_context(file_lock(data / 'run.lock'))
            locks.enter_context(file_lock(data / 'watchlist.lock'))
            _migrate_data(old_data, data)
        for name, contents in programs.items():
            atomic_write(runtime / name, contents)
        write_json(project / 'data/runtime.json', {'data_dir': str(data)})
    return runtime


def launchd_config(project: Path, *, runtime=None) -> bytes:
    project = Path(project).resolve()
    runtime = runtime_dir() if runtime is None else Path(runtime).resolve()
    if runtime.is_relative_to(project) or project.is_relative_to(runtime):
        raise ValueError('The schedule runtime must be outside the source project.')
    data = runtime / 'data'
    return plistlib.dumps({'Label': LABEL,
        'ProgramArguments': [str(Path(sys.executable).resolve()), str(runtime / 'news_digest.py'), '--due'],
        'WorkingDirectory': str(runtime), 'RunAtLoad': True, 'StartInterval': 300,
        'EnvironmentVariables': {'PATH': os.pathsep.join([
            '/Applications/ChatGPT.app/Contents/Resources/codex-cli/CodexCLI.app/Contents/MacOS',
            '/Applications/Codex.app/Contents/Resources', '/usr/local/bin', '/opt/homebrew/bin', os.defpath])},
        'StandardOutPath': str(data / 'scheduler.log'),
        'StandardErrorPath': str(data / 'scheduler-error.log')}, sort_keys=False)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_mutually_exclusive_group(required=True)
    actions.add_argument('--print', action='store_true', dest='print_config')
    actions.add_argument('--install', action='store_true')
    actions.add_argument('--uninstall', action='store_true')
    args = parser.parse_args(argv)
    project = Path(__file__).resolve().parent
    destination = Path.home() / 'Library/LaunchAgents' / (LABEL + '.plist')
    if args.print_config:
        print(launchd_config(project).decode(), end='')
        return 0
    domain = 'gui/' + str(os.getuid())
    if args.uninstall:
        subprocess.run(['launchctl', 'bootout', domain + '/' + LABEL], capture_output=True, check=False)
        destination.unlink(missing_ok=True)
        print('Removed daily news schedule.')
        return 0
    try:
        runtime = prepare_runtime(project)
    except (OSError, ValueError) as exc:
        print('Could not prepare the schedule runtime: ' + str(exc), file=sys.stderr)
        return 1
    destination.parent.mkdir(parents=True, exist_ok=True)
    atomic_write(destination, launchd_config(project, runtime=runtime))
    subprocess.run(['launchctl', 'bootout', domain + '/' + LABEL], capture_output=True, check=False)
    completed = subprocess.run(['launchctl', 'bootstrap', domain, str(destination)],
                               capture_output=True, check=False)
    if completed.returncode:
        print('Schedule file saved, but launchd could not load it. Run this while logged into macOS.', file=sys.stderr)
        return 1
    print('Installed daily 9 a.m. Eastern schedule with five-minute catch-up checks.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
