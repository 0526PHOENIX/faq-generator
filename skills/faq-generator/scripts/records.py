"""Keep operational records in the project workspace, away from deliverables."""
from contextlib import contextmanager
from contextvars import ContextVar
from hashlib import sha256
from pathlib import Path

_directory = ContextVar('faq_record_directory', default=None)
_logging = ContextVar('faq_record_logging', default=False)
_created = ContextVar('faq_created_records', default=None)


def record_path(document, suffix, root=None):
    """One artifact always has the same receipt, in a runner or standalone."""
    root = Path(root or Path.cwd()).resolve()
    identity = sha256(str((root / document).resolve()).encode('utf-8')).hexdigest()[:20]
    directory = root / 'workspace' / 'records' / identity
    path = Path(directory) / (Path(document).stem + suffix)
    created = _created.get()
    if created is not None:
        created.add(path)
    return path


def case_record_paths(config, config_path, root=None):
    """Resolve log and artifact paths without relying on a recording context."""
    root = Path(root or Path.cwd()).resolve()
    workspace = root / 'workspace'
    directory = root / Path(config.get('records_dir') or Path(config_path).parent / 'records')
    if not directory.resolve().is_relative_to(workspace):
        identity = sha256(str((root / config_path).resolve()).encode('utf-8')).hexdigest()[:20]
        directory = workspace / 'records' / identity
    return dict(records_dir=str(directory), log=str(directory / 'events.jsonl'),
                document_receipt=str(record_path(config['document'], '.manifest.json', root)),
                export_receipt=str(record_path(config.get('pdf') or config['document'], '.export.json', root)))


def log_path(path):
    if not _logging.get():
        return None
    if _directory.get() is not None:
        return Path(_directory.get()) / 'events.jsonl'
    path = Path(path).resolve()
    workspace = Path.cwd() / 'workspace'
    if path.is_relative_to(workspace.resolve()):
        return path
    return record_path(path, '.jsonl')


@contextmanager
def recording(directory, keep, receipts=()):
    created = {path for path in Path(directory).glob('*')
               if path.is_file() and (path.name == 'events.jsonl'
                                     or path.name.endswith(('.manifest.json', '.export.json')))}
    created.update(Path(path) for path in receipts)
    tokens = (_directory.set(Path(directory)), _logging.set(keep), _created.set(created))
    try:
        yield
    finally:
        try:
            if not keep:
                created.add(Path(directory) / 'events.jsonl')
                for path in created:
                    path.unlink(missing_ok=True)
                for parent in {path.parent for path in created}:
                    if parent.is_dir() and not any(parent.iterdir()):
                        parent.rmdir()
                folder = Path(directory)
                if folder.is_dir() and not any(folder.iterdir()):
                    folder.rmdir()
        finally:
            _directory.reset(tokens[0])
            _logging.reset(tokens[1])
            _created.reset(tokens[2])
