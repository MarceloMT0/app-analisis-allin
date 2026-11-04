"""Bounded, per-key preparation for immutable or revision-keyed read products."""

from collections import OrderedDict
from threading import Lock


class CompiledReadCache:
    def __init__(self, capacity=8):
        self.capacity = capacity
        self.values = OrderedDict()
        self.lock = Lock()
        self.builds = {}

    def get(self, key, build):
        with self.lock:
            if key in self.values:
                self.values.move_to_end(key)
                return self.values[key]
            build_lock, users = self.builds.get(key, (Lock(), 0))
            self.builds[key] = (build_lock, users + 1)
        try:
            with build_lock:
                with self.lock:
                    if key in self.values:
                        self.values.move_to_end(key)
                        return self.values[key]
                value = build()
                with self.lock:
                    self.values[key] = value
                    while len(self.values) > self.capacity:
                        self.values.popitem(last=False)
                return value
        finally:
            with self.lock:
                _, users = self.builds[key]
                if users == 1:
                    del self.builds[key]
                else:
                    self.builds[key] = (build_lock, users - 1)
