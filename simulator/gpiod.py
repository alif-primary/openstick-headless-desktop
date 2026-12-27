"""Mock libgpiod (v2-style API) for the OpenStick simulator.

Only implements the surface used by scripts/gpio_manager.py:
  gpiod.Chip(path), chip.get_info(), chip.get_line_info(offset),
  gpiod.LineSettings(direction=..., output_value=...),
  gpiod.line.Direction.INPUT / .OUTPUT,
  chip.request_lines(consumer=..., config={offset: settings}) -> Request
  request.get_value(offset), request.set_value(offset, value), request.release(),
  chip.close().

Virtual chips (/dev/gpiochip0, /dev/gpiochip1, /dev/gpiochip2) and their line
states are read from simulator/state.json. This module also makes
os.path.exists() report those /dev paths as present so gpio_manager.overview()
does not skip them on a machine without real GPIO hardware.
"""
import os
import sys

_SIM_DIR = os.path.dirname(os.path.abspath(__file__))
if _SIM_DIR not in sys.path:
    sys.path.insert(0, _SIM_DIR)
import mocklib  # shared state loading/saving + .state.lock

_FAKE_CHIPS = ("/dev/gpiochip0", "/dev/gpiochip1", "/dev/gpiochip2")

_real_exists = os.path.exists


def _exists(path):
    if isinstance(path, bytes):
        try:
            path = path.decode()
        except Exception:
            return _real_exists(path)
    if isinstance(path, str) and path in _FAKE_CHIPS:
        return True
    return _real_exists(path)


os.path.exists = _exists


def _require_simulator(path):
    if os.environ.get("SIMULATOR") != "1":
        raise RuntimeError(
            "gpiod mock: refusing to emulate %s - SIMULATOR=1 is not set. "
            "Launch via simulator/run-sim.sh (or export SIMULATOR=1); note that "
            "sudo and 'python3 -I' drop the environment." % path)


class Direction:
    INPUT = "input"
    OUTPUT = "output"


class LineSettings:
    def __init__(self, direction=None, output_value=0, bias=None, **kwargs):
        self.direction = direction if direction is not None else Direction.INPUT
        self.output_value = output_value
        self.bias = bias


class _LineInfo:
    def __init__(self, offset, used, consumer, name, bias):
        self.offset = offset
        self.used = used
        self.consumer = consumer
        self.name = name
        self.bias = bias


class _ChipInfo:
    def __init__(self, name, label, num_lines):
        self.name = name
        self.label = label
        self.num_lines = num_lines


class _Request:
    def __init__(self, chip, consumer, config):
        self.chip = chip
        self.consumer = consumer
        self.config = config
        self._released = False

    def get_value(self, offset):
        return self.chip._get_value(int(offset))

    def set_value(self, offset, value):
        self.chip._set_value(int(offset), 1 if value else 0)

    def release(self):
        self._released = True

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False


class Chip:
    def __init__(self, path):
        if isinstance(path, bytes):
            path = path.decode()
        _require_simulator(path)
        self.path = path
        state = mocklib.load_state()
        chips = state.get("gpio", {}).get("chips", {})
        key = path
        if key not in chips and os.path.basename(path) in (
                "gpiochip0", "gpiochip1", "gpiochip2"):
            key = "/dev/" + os.path.basename(path)
        if key not in chips:
            raise OSError("No such file or directory: '%s'" % path)
        self._key = key
        self._cfg = chips[key]
        self._closed = False
        self._num_lines = int(self._cfg.get("num_lines", 0))
        self._used = self._cfg.get("used", {}) or {}
        self._biases = self._cfg.get("biases", {}) or {}
        self._values = {}
        raw_vals = self._cfg.get("values", {}) or {}
        for off in range(self._num_lines):
            try:
                self._values[off] = int(raw_vals.get(str(off), 0)) & 1
            except (TypeError, ValueError):
                self._values[off] = 0

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        self.close()
        return False

    def get_info(self):
        return _ChipInfo(self._cfg.get("name", os.path.basename(self._key)),
                         self._cfg.get("label", ""), self._num_lines)

    def get_line_info(self, offset):
        off = int(offset)
        if off < 0 or off >= self._num_lines:
            raise ValueError("line offset %d out of range" % off)
        used = str(off) in self._used
        consumer = self._used.get(str(off), "") if used else ""
        bias = self._biases.get(str(off), "disabled")
        return _LineInfo(off, used, consumer, "", bias)

    def request_lines(self, *args, consumer=None, config=None, **kwargs):
        if config is None and args:
            config = args[0]
        if not config:
            raise ValueError("no lines requested")
        for off, settings in config.items():
            off = int(off)
            if off < 0 or off >= self._num_lines:
                raise ValueError("line offset %d out of range" % off)
            if str(off) in self._used:
                raise OSError("line %d is already requested" % off)
            direction = getattr(settings, "direction", Direction.INPUT)
            if direction == Direction.OUTPUT:
                self._set_value(off, 1 if getattr(settings, "output_value", 0) else 0)
        return _Request(self, consumer, config)

    def _get_value(self, offset):
        return self._values.get(offset, 0)

    def _set_value(self, offset, value):
        self._values[offset] = 1 if value else 0
        with mocklib.state_lock():
            state = mocklib.load_state()
            chip = state.setdefault("gpio", {}).setdefault("chips", {}).get(self._key)
            if chip is not None:
                chip.setdefault("values", {})[str(offset)] = self._values[offset]
                mocklib.save_state(state)

    def close(self):
        self._closed = True


class _LineNamespace:
    Direction = Direction


line = _LineNamespace()
