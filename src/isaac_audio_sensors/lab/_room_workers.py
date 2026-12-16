"""Persistent, process-local acoustic streams for independent Lab rooms."""

from __future__ import annotations

import gc
import multiprocessing
from contextlib import ExitStack, suppress
from dataclasses import dataclass, replace

from isaac_audio_sensors.core.backends._analytic.signals import waveform_batch
from isaac_audio_sensors.core.backends.base import get_backend
from isaac_audio_sensors.core.types import (
    AcousticEnvironmentSpec,
    AudioSceneSnapshot,
    AudioSourceSpec,
    MicrophoneArraySpec,
)


@dataclass(frozen=True)
class RoomLayout:
    """Send static source metadata once. Tick requests carry poses and clocks."""

    array: MicrophoneArraySpec
    sources: tuple[dict, ...]
    environment: AcousticEnvironmentSpec

    def snapshot(self, slot, pose):
        ap, aq, sp, sq = pose
        return AudioSceneSnapshot(
            stage_id=f"geometry-env-{slot}",
            arrays=(replace(self.array, position_world=ap, orientation_world_quat=aq),),
            sources=tuple(
                AudioSourceSpec(**spec, position_world=xyz, orientation_world_quat=quat)
                for spec, xyz, quat in zip(self.sources, sp, sq, strict=True)
            ),
            environment=self.environment,
        )


class _PreparedRoom:
    """The Lab process owns USD. Only prepared acoustic objects cross the pipe."""

    closed = False
    issues = ()
    _last_time = None

    def __init__(self, provider, objects):
        self.provider = provider
        self.objects = objects
        self._synced = None

    def refresh(self, time=None):
        if self.objects is not self._synced:
            self.provider.sync(self.objects, valid=True)
            self._synced = self.objects


def _serve(pipe, objects, options, layout, provider_type):
    with pipe, ExitStack() as stack:
        try:
            rooms = {}
            for slot, geometry in objects.items():
                provider = provider_type(options["geometry_config"].library_path)
                stack.callback(provider.close)
                room = _PreparedRoom(provider, geometry)
                producer = get_backend(
                    "geometry_acoustics", acoustic_scene=room, **options
                )
                stack.callback(producer.close)
                rooms[slot] = producer
            # In this private process, dependencies and the room owners
            # live until shutdown. Keep them out of full cyclic scans,
            # which otherwise stall simultaneous listeners. New streams
            # and per-update objects remain subject to ordinary collection.
            gc.collect()
            gc.freeze()
            stack.callback(gc.unfreeze)
            pipe.send(None)
            while (request := pipe.recv()) is not None:
                resets, jobs = request
                for slot in resets:
                    rooms[slot].reset()
                results = {}
                with waveform_batch():
                    for slot, geometry, pose, window in jobs:
                        producer = rooms[slot]
                        if geometry is not None:
                            producer.session.objects = geometry
                        results[slot] = producer.propagate(
                            layout.snapshot(slot, pose), "array", window
                        )
                pipe.send(results)
        except EOFError:
            return
        except Exception as exc:
            pipe.send(exc)


class RoomWorkers:
    """One ordered request per worker, with permanent round-robin ownership."""

    def __init__(self, producers, count, layout):
        ctx = multiprocessing.get_context("spawn")
        self.processes = []
        self.pipes = []
        self.producers = producers
        self.geometry = [p.session.objects for p in producers]
        first = producers[0]
        options = dict(
            geometry_config=first.config,
            effects=first.effects,
            speed_of_sound_mps=first.speed,
        )
        try:
            for i in range(count):
                objects = {j: self.geometry[j] for j in range(i, len(producers), count)}
                parent, child = ctx.Pipe()
                self.pipes.append(parent)
                with child:
                    worker = ctx.Process(
                        target=_serve,
                        args=(child, objects, options, layout, type(first.provider)),
                        daemon=True,
                    )
                    worker.start()
                    self.processes.append(worker)
            self._receive()
        except BaseException:
            self.close()
            raise

    def _receive(self):
        results = {}
        for pipe in self.pipes:
            response = pipe.recv()
            if isinstance(response, Exception):
                raise response
            if response:
                results.update(response)
        return results

    def run(self, windows, resets=()):
        if not self.pipes:
            raise RuntimeError("Native room workers are closed.")
        requests = [([], []) for _ in self.pipes]
        for i in resets:
            requests[i % len(requests)][0].append(i)
        for i, (pose, window) in windows.items():
            producer = self.producers[i]
            session = producer.session
            reset, jobs = requests[i % len(requests)]
            session.refresh(session._last_time)
            producer._check_scene()
            if session.provider is None or session.provider.closed:
                raise RuntimeError(
                    "Geometry requires an active verified scene provider."
                )
            if session.provider is not producer.provider:
                reset.append(i)
            # A complete USD refresh replaces the object mapping. Pose-only
            # emitter motion needs no geometry transfer or provider rebuild.
            update = (
                session.objects if session.objects is not self.geometry[i] else None
            )
            jobs.append((i, update, pose, window))
        try:
            for pipe, request in zip(self.pipes, requests, strict=True):
                pipe.send(request)
            results = self._receive()
        except BaseException:
            # Never consume a late reply from a partially advanced batch.
            self.close()
            raise
        for i in windows:
            producer = self.producers[i]
            producer.provider = producer.session.provider
            self.geometry[i] = producer.session.objects
        return results

    def close(self):
        for pipe in self.pipes:
            with suppress(OSError):
                pipe.send(None)
            pipe.close()
        self.pipes.clear()
        for process in self.processes:
            process.join(timeout=5)
            if process.is_alive():
                process.terminate()
                process.join()
        self.processes.clear()
