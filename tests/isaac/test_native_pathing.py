"""Native Steam route filtering, visibility and automatic probe search."""

import ctypes as C
import os
from pathlib import Path

import numpy as np
import pytest

from isaac_audio_sensors.core.backends._analytic.arrival import Trajectory
from isaac_audio_sensors.isaac.acoustic_scene._path_stream import (
    GeometryHistory,
    RetardedRouteStream,
    SegmentQuery,
)
from isaac_audio_sensors.isaac.acoustic_scene._paths import (
    ProbeRoutes,
    Route,
    RouteFilter,
)
from isaac_audio_sensors.isaac.acoustic_scene.steam import (
    ContextSettings,
    Handle,
    Material,
    MeshSettings,
    SceneSettings,
    SteamScene,
)


def test_unqualified_binary_is_rejected_before_loading(tmp_path, monkeypatch):
    path = tmp_path / "libphonon.so"
    path.write_bytes(b"unqualified")
    monkeypatch.setattr(C, "CDLL", lambda *_: pytest.fail("Loaded unqualified code"))
    with pytest.raises(ValueError, match="requalification.*SHA-256"):
        SteamScene(path)


@pytest.fixture
def native_filter():
    path = Path(os.environ.get("IAS_PATHING_LIBRARY", "build/native/libias_pathing.so"))
    if not path.is_file():
        pytest.skip("Experimental Steam selected-route build is not installed.")
    pytest.importorskip("scipy")
    lib = C.CDLL(str(path.resolve()))
    lib.iplContextCreate.argtypes = [C.POINTER(ContextSettings), C.POINTER(Handle)]
    lib.iplContextRelease.argtypes = [C.POINTER(Handle)]
    p = C.POINTER
    specs = {
        "iplEmbreeDeviceCreate": (C.c_int, [Handle, Handle, p(Handle)]),
        "iplEmbreeDeviceRelease": (None, [p(Handle)]),
        "iplSceneCreate": (C.c_int, [Handle, p(SceneSettings), p(Handle)]),
        "iplSceneRelease": (None, [p(Handle)]),
        "iplSceneCommit": (None, [Handle]),
        "iplStaticMeshCreate": (C.c_int, [Handle, p(MeshSettings), p(Handle)]),
        "iplStaticMeshAdd": (None, [Handle, Handle]),
        "iplStaticMeshRelease": (None, [p(Handle)]),
    }
    for name, (restype, argtypes) in specs.items():
        fn = getattr(lib, name)
        fn.restype, fn.argtypes = restype, argtypes
    context = Handle()
    assert (
        lib.iplContextCreate(
            C.byref(ContextSettings(version=0x040801)), C.byref(context)
        )
        == 0
    )
    renderer = RouteFilter(lib, context)
    try:
        yield renderer, context
    finally:
        renderer.close()
        lib.iplContextRelease(C.byref(context))


def render_route(renderer, route, gain=1.0, max_delay_s=1.0):
    """Exercise the production stream with a stationary source and a clear path."""
    source, mic = Trajectory(), Trajectory()
    source.observe(0, route.points[0], None)
    mic.observe(0, route.points[-1], None)
    history = GeometryHistory()
    history.append(0, lambda a, b: np.zeros(len(a), bool))
    stream = RetardedRouteStream(16000, 1, max_delay_s, renderer.equalizer)
    samples = np.zeros(4800)
    samples[8] = 1  # Include both interpolation neighbors at fractional delays.
    stream.append(0, samples, [[route]])
    return stream.read(
        len(samples), source, [mic], history, directional_gain=lambda *args: gain
    )[0, 8:]


def test_native_route_delay_gain_weight_and_settling(native_filter):
    native_filter, _ = native_filter
    for distance in (5.706, 9.494):
        route = Route(
            (0, 0),
            np.array([[0, 0, 0], [distance / 2, 0, 0], [distance, 0, 0]]),
            distance,
            0.3,
            (1.0, 1.0, 1.0),
        )
        impulse = render_route(native_filter, route)
        assert abs(np.argmax(abs(impulse)) - distance / 343 * 16000) <= 1
        # Native finite interpolation/resampling filters have small passband ripple.
        np.testing.assert_allclose(
            np.sum(impulse), 0.3 / (4 * np.pi * distance), rtol=0.001
        )
        doubled = render_route(native_filter, route, gain=2.0)
        np.testing.assert_allclose(doubled, 2 * impulse, atol=1e-9)
        # A prior different EQ must not contaminate the next route's native state.
        native_filter.equalizer((0.3, 0.2, 0.1))
        np.testing.assert_array_equal(render_route(native_filter, route), impulse)
    with pytest.raises(ValueError, match="horizon"):
        render_route(native_filter, route, max_delay_s=0.001)


def test_native_segment_query_half_open_boundary_and_visibility(native_filter):
    renderer, context = native_filter
    lib = renderer.lib
    scene, device, mesh = Handle(), Handle(), Handle()
    try:
        assert (
            lib.iplEmbreeDeviceCreate(context, C.byref(C.c_byte()), C.byref(device))
            == 0
        )
        assert (
            lib.iplSceneCreate(
                context, C.byref(SceneSettings(type=1, embree=device)), C.byref(scene)
            )
            == 0
        )
        vertices = np.array(
            [[0, -2, -2], [0, 2, -2], [0, 2, 2], [0, -2, 2]], np.float32
        )
        triangles = np.array([[0, 1, 2], [0, 2, 3]], np.int32)
        indices = np.zeros(2, np.int32)
        material = Material()
        settings = MeshSettings(
            4,
            2,
            1,
            vertices.ctypes.data,
            triangles.ctypes.data,
            indices.ctypes.data,
            C.pointer(material),
        )
        assert lib.iplStaticMeshCreate(scene, C.byref(settings), C.byref(mesh)) == 0
        lib.iplStaticMeshAdd(mesh, scene)
        lib.iplSceneCommit(scene)
        query = SegmentQuery(lib, scene)
        starts = np.array([[1, 0, 0], [1, 0, 0], [0, 0, 0], [1, 3, 0]], float)
        ends = np.array([[-1, 0, 0], [0, 0, 0], [-1, 0, 0], [-1, 3, 0]], float)
        np.testing.assert_array_equal(query(starts, ends), [True, False, True, False])
        with pytest.raises(RuntimeError, match="failed"):
            query([[np.nan, 0, 0]], [[0, 0, 0]])
    finally:
        if mesh:
            lib.iplStaticMeshRelease(C.byref(mesh))
        if scene:
            lib.iplSceneRelease(C.byref(scene))
        if device:
            lib.iplEmbreeDeviceRelease(C.byref(device))


@pytest.fixture
def probe_scenes(native_filter):
    renderer, context = native_filter
    lib = renderer.lib
    device, scenes, meshes = Handle(), [], []
    assert lib.iplEmbreeDeviceCreate(context, C.byref(C.c_byte()), C.byref(device)) == 0

    def make(blocker=0, *, faces=None):
        scene = Handle()
        assert (
            lib.iplSceneCreate(
                context, C.byref(SceneSettings(type=1, embree=device)), C.byref(scene)
            )
            == 0
        )
        scenes.append(scene)
        if faces is None:
            faces = [[[-3, 0, -3], [3, 0, -3], [3, 0, 3], [-3, 0, 3]]]
        if blocker:
            faces.append(
                [[0, 0, -blocker], [0, 3, -blocker], [0, 3, blocker], [0, 0, blocker]]
            )
        vertices = np.array(faces, np.float32).reshape(-1, 3)
        triangles = np.array(
            [[4 * i, 4 * i + 1, 4 * i + 2] for i in range(len(faces))]
            + [[4 * i, 4 * i + 2, 4 * i + 3] for i in range(len(faces))],
            np.int32,
        )
        indices = np.zeros(len(triangles), np.int32)
        material = Material()
        settings = MeshSettings(
            len(vertices),
            len(triangles),
            1,
            vertices.ctypes.data,
            triangles.ctypes.data,
            indices.ctypes.data,
            C.pointer(material),
        )
        mesh = Handle()
        assert lib.iplStaticMeshCreate(scene, C.byref(settings), C.byref(mesh)) == 0
        meshes.append(mesh)
        lib.iplStaticMeshAdd(mesh, scene)
        lib.iplSceneCommit(scene)
        return scene

    try:
        yield lib, context, make
    finally:
        for mesh in meshes:
            lib.iplStaticMeshRelease(C.byref(mesh))
        for scene in scenes:
            lib.iplSceneRelease(C.byref(scene))
        lib.iplEmbreeDeviceRelease(C.byref(device))


def test_automatic_native_paths_visibility_timing_and_coverage(probe_scenes):
    lib, context, make = probe_scenes
    floor, screen, closed = make(0), make(0.6), make(4)
    paths = ProbeRoutes(lib, floor, [[-3, 0, -3], [3, 3, 3]], 0.5, 1.2, 512)
    renderer = RouteFilter(lib, context)
    try:
        assert paths.count > 20
        source, mic = (2, 1.2, 0), (-2, 1.2, 0)
        assert paths.find(floor, source, mic) == ((), "los")
        routes, state = paths.find(screen, source, mic)
        assert state == "selected" and routes
        assert sum(r.weight for r in routes) <= 1.00001
        assert any(np.max(r.points[1:-1, 2]) > 0.6 for r in routes)
        assert any(np.min(r.points[1:-1, 2]) < -0.6 for r in routes)
        # Any path around this screen is at least two diagonal legs.
        lower_bound = 2 * np.sqrt(2**2 + 0.6**2)
        for route in routes:
            assert route.length_m >= lower_bound - 1e-5
            impulse = render_route(renderer, route)
            eq = renderer.equalizer(route.eq)
            expected = route.length_m / 343 * 16000 + np.argmax(abs(eq))
            assert abs(np.argmax(abs(impulse)) - expected) <= 1
        assert paths.find(closed, source, mic) == ((), "no_selected_route")
        restored, _ = paths.find(screen, source, mic)
        for a, b in zip(routes, restored, strict=True):
            np.testing.assert_array_equal(a.points, b.points)
            assert (a.weight, a.eq) == (b.weight, b.eq)
        with pytest.raises(RuntimeError, match="outside probe coverage"):
            paths.find(closed, (8, 1.2, 0), mic)
    finally:
        renderer.close()
        paths.close()
        paths.close()


def test_probe_capacity_fails_before_unbounded_bake(probe_scenes):
    lib, _, make = probe_scenes
    with pytest.raises(RuntimeError, match="capacity"):
        ProbeRoutes(lib, make(0), [[-3, 0, -3], [3, 3, 3]], 0.01, 1.2, 512)


@pytest.mark.parametrize("spacing", [1.0, 0.5, 0.25])
@pytest.mark.parametrize("source_z", [6.0, 6.45])
def test_corridor_probe_refinement_preserves_weights_and_detour(
    probe_scenes, spacing, source_z
):
    lib, _, make = probe_scenes
    # L-shaped free space; coordinates below are Steam Y-up metres.
    polygon = [(0, 0), (8, 0), (8, 8), (6, 8), (6, 2), (0, 2)]
    faces = [
        [[0, 0, 0], [8, 0, 0], [8, 0, 2], [0, 0, 2]],
        [[6, 0, 2], [8, 0, 2], [8, 0, 8], [6, 0, 8]],
    ]
    for (x, z), (u, v) in zip(polygon, polygon[1:] + polygon[:1], strict=True):
        faces.append([[x, 0, z], [u, 0, v], [u, 3, v], [x, 3, z]])
    scene = make(faces=faces)
    paths = ProbeRoutes(lib, scene, [[0, 0, 0], [8, 3, 8]], spacing, 1.2, 1024)
    try:
        # Include both maintained apertures, the raised microphone and a source
        # exactly aligned with an old lattice point (previous near-total dropout).
        offsets = [
            (-0.033, -0.033, 0),
            (-0.033, 0.033, 0),
            (0.033, 0.033, 0),
            (0.033, -0.033, 0),
            (-0.03, -0.03, 0),
            (-0.03, 0.03, 0),
            (0.03, 0.03, 0),
            (0.03, -0.03, 0),
            (0, 0, 0.04),
        ]
        for dx, dz, dy in offsets:
            source = np.array([7, 1.2, source_z])
            mic = np.array([1 + dx, 1.2 + dy, 1 + dz])
            routes, state = paths.find(scene, source, mic)
            assert state == "selected"
            assert sum(r.weight for r in routes) == pytest.approx(1, abs=2e-6)
            corner = np.array([6, 1.2, 2])
            lower = np.linalg.norm(source - corner) + np.linalg.norm(
                (mic - corner)[[0, 2]]
            )
            assert all(r.length_m >= lower - 1e-5 for r in routes)
    finally:
        paths.close()
