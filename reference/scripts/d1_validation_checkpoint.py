"""Local scientific validation checkpoints, independent of agent routing."""
from contextlib import contextmanager
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import re
import sys
import threading
import time


def encoded(value):
    return (json.dumps(value, sort_keys=True, indent=2, allow_nan=False)+'\n').encode()


def runtime():
    return dict(python=sys.version, executable=sys.executable,
                packages={p: importlib.metadata.version(p) for p in ('numpy', 'qiskit')},
                threads={p: os.environ.get(p) for p in
                         ('OPENBLAS_NUM_THREADS', 'OMP_NUM_THREADS', 'MKL_NUM_THREADS')})


def atomic_write(path, data):
    path = Path(path)
    temporary = path.with_name(path.name+'.pending')
    with temporary.open('wb') as out:
        out.write(data)
        out.flush()
        os.fsync(out.fileno())
    # Windows indexers/OneDrive can briefly hold an existing file open without
    # delete sharing. Keep the old checkpoint intact during bounded retries.
    for attempt in range(6):
        try:
            os.replace(temporary, path)
            break
        except PermissionError:
            if attempt == 5:
                raise
            time.sleep(0.05 * (attempt+1))


class Checkpoint:
    """Hashes detect accidental corruption; checkpoints are local trusted data.

    Only completed stages are reused. A failed/interrupted stage is rerun in
    full. A new directory is required for an independent fresh validation.
    """
    def __init__(self, directory, config, binding, *, resume=False):
        self.directory = Path(directory)
        self.config, self.binding = config, binding
        self.identity = dict(schema='d1-checkpoint-v1', config=config,
                             sources=binding(), runtime=runtime())
        self.started = time.monotonic()
        self.manifest = dict(identity=self.identity, completed={})
        self.resume = resume
        self.mutex = threading.Lock()

    def event(self, event, **fields):
        row = dict(event=event, elapsed_seconds=round(time.monotonic()-self.started, 3), **fields)
        line = json.dumps(row, sort_keys=True, allow_nan=False)+'\n'
        with self.mutex:
            with (self.directory/'events.jsonl').open('ab') as out:
                out.write(line.encode())
            print(line.rstrip(), flush=True)

    def fresh(self):
        if self.binding() != self.identity['sources']:
            raise ValueError('checkpoint source bindings changed')

    @contextmanager
    def open(self):
        self.directory.mkdir(parents=True, exist_ok=True)
        lock = self.directory/'running.lock'
        # Never silently steal a live or abandoned lock.
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        try:
            os.write(fd, str(os.getpid()).encode())
            path = self.directory/'checkpoint.json'
            if self.resume:
                self.manifest = json.loads(path.read_bytes())
                if self.manifest.get('identity') != self.identity:
                    raise ValueError('checkpoint identity differs; use a fresh directory')
                for key, item in self.manifest['completed'].items():
                    self.validate(key, item)
            elif path.exists():
                raise ValueError('checkpoint exists; use --resume or a fresh directory')
            else:
                atomic_write(path, encoded(self.manifest))
            self.event('configuration', **self.config, runtime=self.identity['runtime'],
                       source_count=len(self.identity['sources']), resumed=self.resume)
            yield self
        except KeyboardInterrupt:
            self.event('interrupted', resume='Repeat command with --resume; unfinished stage restarts')
            raise
        finally:
            os.close(fd)
            lock.unlink()

    def validate(self, key, item):
        if not re.fullmatch(r'[A-Za-z0-9_.-]+', key):
            raise ValueError('invalid checkpoint stage key')
        if set(item) != {'result', 'sha256'} or hashlib.sha256(encoded(item['result'])).hexdigest() != item['sha256']:
            raise ValueError('checkpoint result digest differs')

    def stage(self, key, operation):
        if not re.fullmatch(r'[A-Za-z0-9_.-]+', key):
            raise ValueError('invalid checkpoint stage key')
        self.fresh()
        if key in self.manifest['completed']:
            item = self.manifest['completed'][key]
            self.validate(key, item)
            self.event('reused', stage=key)
            return item['result']
        self.event('started', stage=key)
        stop = threading.Event()
        def heartbeat():
            while not stop.wait(30):
                self.event('progress', stage=key, completed=len(self.manifest['completed']))
        thread = threading.Thread(target=heartbeat, daemon=True)
        thread.start()
        try:
            result = operation()
            self.fresh()
            item = dict(result=result, sha256=hashlib.sha256(encoded(result)).hexdigest())
            updated = dict(self.manifest, completed=self.manifest['completed'] | {key: item})
            atomic_write(self.directory/'checkpoint.json', encoded(updated))
            self.manifest = updated
            self.event('completed', stage=key)
            return result
        except BaseException as exc:
            self.event('failed', stage=key, error=type(exc).__name__)
            raise
        finally:
            stop.set()
            thread.join()
