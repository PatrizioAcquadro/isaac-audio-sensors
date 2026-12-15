"""Temporary, process-private measurement buffers for long Isaac runs."""

import json
import tempfile


class CaptureSpool:
    """Drain per-tick diagnostics to disk and reconstruct them for offline scoring.

    Keep only a stride of timing rows during simulation. Array columns retain
    dtype and shape. PCM is sample-major on disk to support fractional blocks.
    The caller owns every file through its ExitStack.
    """

    def __init__(self, cleanup, directory):
        self.cleanup = cleanup
        self.directory = directory
        self.rows = self._file()
        self.columns = {}

    def _file(self):
        return self.cleanup.enter_context(tempfile.TemporaryFile(dir=self.directory))

    def write(self, rows, stride, **columns):
        import numpy as np

        if len(rows) >= stride:
            self.rows.write(json.dumps(rows.pop(0), allow_nan=False).encode() + b"\n")
        if columns["counts"]:
            counts = columns["counts"]
            counts[0] = counts[0].cpu()
            if columns["pcm"][0].shape[-1] != int(counts[0]):
                raise ValueError("Padded capture")
        for name, items in columns.items():
            if not items:
                continue
            item = items.pop()
            if name == "observations":
                for field, array in item.items():
                    self._append(("observations", field), array[None])
            elif name == "clock":
                for i, value in enumerate(item):
                    self._append(("clock", i), value.cpu().numpy()[None])
            else:
                array = item if isinstance(item, np.ndarray) else item.cpu().numpy()
                if name in ("pcm", "source"):
                    self._append(name, np.moveaxis(array, -1, 0))
                else:
                    self._append(name, array[None])

    def _append(self, name, values):
        import numpy as np

        if name not in self.columns:
            self.columns[name] = (self._file(), values.dtype, values.shape[1:])
        stream, dtype, shape = self.columns[name]
        if values.dtype != dtype or values.shape[1:] != shape:
            raise ValueError(f"Capture layout changed for {name}")
        stream.write(np.ascontiguousarray(values))

    def read_rows(self, tail):
        self.rows.seek(0)
        return [json.loads(line) for line in self.rows] + tail

    def restore(self, **columns):
        import numpy as np
        import torch

        # Decode counts before splitting the PCM stream into its exact blocks.
        for key in sorted(self.columns, key=lambda name: name == "pcm"):
            stream, dtype, shape = self.columns[key]
            stream.seek(0)
            data = np.fromfile(stream, dtype=dtype).reshape((-1, *shape))
            if isinstance(key, tuple):
                name, index = key
                if not columns[name]:
                    columns[name].extend({} for _ in data)
                for row, value in zip(columns[name], data, strict=True):
                    row[index] = (
                        value if name == "observations" else torch.as_tensor(value)
                    )
            elif key in ("pcm", "source"):
                array = np.moveaxis(data, 0, -1)
                if key == "source":
                    columns[key].append(array)
                else:
                    counts = [int(v) for v in columns["counts"]]
                    columns[key].extend(torch.from_numpy(array).split(counts, dim=-1))
            else:
                columns[key].extend(torch.from_numpy(data).unbind())
        columns["clock"][:] = [(row[0], row[1]) for row in columns["clock"]]
