# Geometry Acoustics

Current contract: optional prepared-USD producer, Steam 4.8.1 direct/planar
transmission plus corrected native PRA 0.10.1 specular reflections. Selected-route
NLOS and shared PRA diffuse pressure are explicit options, separately or together.
08.2 is complete within its declared bounds, including combined native and actual RTX Sim/Lab controls. The
diffuse conditioned-cube late-response failure remains diagnostic under the approved decision. See
[[implementation_phases/r10-geometry-acoustics-integration|R10]] for remaining work
and [[decisions/robot-audition-fidelity|the approved fidelity boundary]].

## Scene and materials

`AcousticSceneSession(stage, roots=None)` imports composed polygon meshes, concave
faces/holes, supported primitives and instances. Coordinates become meters/Y-up
for Steam. Curved primitives are polygonal approximations; unsupported subdivision,
deformation and point instancers need explicit acoustic representations.

USD is the authority. `ias:acoustic_geometry` replaces an owner's visual geometry;
explicit proxies may be outside roots or hidden. Otherwise eligible physical
surfaces include robot/housing geometry. Guides, technical prims and conventional
duplicate collider representations are excluded with reasons. Unusual duplicate
authoring needs explicit inclusion/proxies; there is no automatic decimation or
bounding-box replacement. Room containment never crops the acoustic scene.

Caches separate geometry, materials, assemblies and poses. USD notices trigger
selective updates; live PhysX poses are read even without USD transform writes.
Static resources are reused; reset/close release owned native state. Native OBJ
coordinates are compared with USD after motion (the former matrix ABI error is fixed).

Coefficient precedence is per family: prim/construction override, bound acoustic
material, configured semantic/name association, scene fallback. Invalid explicit
values fail. Defaults: `pra.hard_surface` absorption, nominal scattering 0.05 and
opaque transmission without a usable curve. Inferred associations are not calibration.

The shared catalog preserves source bands; `resolve_material_coefficients()`
defaults to six analytic bands and `band_centers_hz=None` retains native bands.
There are 23 absorption and seven documented scattering-only presets; the latter
retain their source conditions and must not double-count modeled furniture.
`ias:scattering_material_id` selects scattering independently. Legacy nominal
presets remain explicit choices; generic wood/glass/metal names do not silently
supply transmission. Per-family fallback provenance remains visible.

Steam absorption/transmission use 400/2500/15000 Hz, log-frequency interpolation
and endpoint hold; 15 kHz extrapolation is not measured material data. Scattering
uses the 1 kHz value. Transmission mapping is the qualified amplitude conversion
`10**(-loss_db/20)`, once. `ias:acoustic_partition_id`/component identity group
consistent coplanar fragments; proximity/labels alone do not merge constructions.
Closed/nonplanar assemblies are opaque with an explicit limit. Thick/sequential
construction transmission and the rejected paired-face proxy are not supported.

Python and Kit share USD edits, current edit target, coefficient-family precedence,
proxies, mixed values, persisted defaults and Undo/Redo. Preparation/native verification
states are not evidence of propagated PCM. Kit operating controls share this prepared scene.

## Signal producer

`GeometryAcoustics` receives a prepared session and `GeometryAcousticsConfig`,
returns one `MicrophoneSignalBlock`, and feeds unchanged perception. The session
is caller-owned. Native dependencies load lazily and are not bundled/downloaded.
Static TOML selection remains rejected because it cannot supply a live prepared stage.
Kit supports the same prepared-session workflow described below.

Geometry owns occlusion and rejects precomputed `SourceOcclusion`. Steam reflection
reconstruction is disabled; positive native PRA image orders own specular paths.
The adapter removes PRA's fixed fractional-filter latency once, retaining physical
path delays. Gains and signed source-departure/mic-arrival directivity apply once.
The direct path batches channel delay kernels and sums into a single response
buffer per microphone. Each channel retains its own Steam filter and delay.
For omnidirectional endpoints with flat material response, the adapter
also batches reflected delays across receivers. It keeps the per-channel
path order and omits invisible and direct paths from this sum. Larger banks
(over 8,192 candidate image and microphone combinations), directional
patterns and colored materials use the per-channel path.
Banded specular material synthesis uses native minimum-phase filters, not measured
material phase. Normalize the material spectrum before that conversion and apply
its level, geometric spreading and signed directivity afterward: the numerical
log-spectrum floor must not make material phase depend on distance or erase a
negative directivity gain. The lowest band extends to DC, consistently with flat
material synthesis. Steam frequency-dependent EQ renders internally at >=48 kHz and
resamples with impulse-area preservation to avoid its unstable 16 kHz Nyquist term;
flat direct/transmission gain uses the native frequency-independent one-tap path.

Receiver-clock convolution retains source and filter history. RIR changes
crossfade without restarting on fragmented reads. Each stream reuses the
last real FFT of its impulse response only with the same response and FFT
length. This also covers the old side of a crossfade. Lab resolves a
shared file once per process and acquisition while it remains in the
16-entry cache. The response cache includes provider entry count so that
removing an obstacle invalidates paths even at a fixed pose with no new
mesh builds or transform updates.
Every room schedules its own emission interval and owns its propagation,
convolution and effects state. Later acquisitions check the file again.

This intermediate quasi-static motion
model is not general retarded moving-scene transport. Gaps/reconfiguration reset
context, rewind requires reset, provider replacement resets streams, and array
cursors remain independent. A failed render discards all stream/native-field state
in that producer environment; the next successful read reports discontinuity.
Other environment producers and caller-owned sessions remain independent. Channel response is included in complete responses.
No observation, recording or Lab schema contains provider paths.

## Python and Kit operating workflow

Python callers retain the existing `AcousticSceneSession` plus
`GeometryAcousticsConfig` APIs and own their session. In Kit, import the current
stage or selected roots under **Acoustic Scene**, retaining material/proxy edits.
Under **Advanced Tools / Sensor Settings & Debug**, select `geometry_acoustics`,
enter the qualified Steam/PRA library paths and enable NLOS/diffuse only when needed.
**Geometry Advanced** exposes the existing native resource, timing and sampling
settings. Defaults match Python; air absorption remains unsupported. The existing
explicit environment metadata selection remains required. Geometry itself owns
propagation; Analytic solver/occlusion controls are disabled and are not applied.

**Configure** applies pending settings and resets the previous sensor. It verifies
scene preparation, the selected libraries, specular ABI and enabled NLOS/diffuse
extensions before Start. Missing capabilities fail with recovery guidance, never
an Analytic fallback. Endpoint coverage is checked at capture time. **Start**
rejects unapplied backend/Geometry changes. The controller owns the shared session:
widget teardown preserves it, sensor close releases its borrowing producer, and
stage replacement/shutdown close the producer before its scene. Authoring edits
and Undo/Redo invalidate old presentation without introducing a second scene.
The sensor refreshes geometry at its simulation boundaries; panel polling does
not independently refresh an active sensor's geometry clock.

Binding v7 adds optional `geometry_acoustics` operating settings and roots.
Older v7 files load native defaults with NLOS/diffuse disabled. Native handles and
verified state are never serialized; import closes the old session and requires
configuration against the current stage. Invalid geometry settings fail preflight.

Simulation diagnostics show preparation/provider/PCM state, material defaults and
issues, active components, native probe counts/rebakes and per-source/channel
coverage. NLOS coverage is copied into each block so later captures cannot rewrite
historical diagnostics. Material details and affected prims remain in Acoustic
Scene. `no_selected_route` does not establish physical silence or perceptual
unreliability. Received RMS, events, bearings and confidence retain the common
observed-signal path; provider geometry never enters observation fields.

## Native build and reproduction

The current specular bridge prechecks complete generating-polygon chains before
obstruction scans and tests each two-sided polygon once as an obstruction.
Rebuild the native library to obtain this behavior; updating Python alone leaves
an old binary unchanged. Geometry loads/validates its required DSP at producer
initialization. The opt-in
[[experiments/consumer-audio-runtime-performance#Combined indoor qualification — 2026-10-14|first-scene runtime profile]]
uses an explicit six-face closed-interior representation whose tested PCM matches
the original solids exactly; this is not automatic removal of arbitrary scene
faces. Rendered geometry and consumer-owned acoustic preparation stay explicit.

### Build the qualified providers

Use the **matching checkout** with a Python 3.12 environment and a new
workspace on Ubuntu 24.04 x86-64. The release wheel alone does not include
these tools or recognize the new binaries. Supply both paths and PRA 0.10.1 even for
order zero. Steam handles direct sound. The specular bridge adds reflections
and the transport interface for diffuse sound. For NLOS, replace the direct
library with the pathing build.

The tested toolchain used GCC/G++ 13.3.0-6ubuntu2~24.04.2, binutils
2.42-4ubuntu2.11, glibc development files 2.39-0ubuntu8.13, CMake 3.28.3
and Eigen 3.4.0. Provide Git, Bash, Make, curl, patch, tar and standard GNU
tools. Allow several GiB of scratch space and access to GitHub and PyPI.
Use a path without spaces. Start at the checkout root. Check
`cmake --version`, the Eigen include directory and [Python venv support](getting-started.md#python-312-on-a-minimal-ubuntu-host)
before starting the downloads. On minimal Ubuntu 24.04 systems with the
compiler toolchain and standard runtime libraries already installed,
you can stage missing CMake and Eigen packages locally in a fresh shell.

```bash
prefix=$(mktemp -d)
(
  cd "$prefix" || exit 1
  apt-get download cmake cmake-data libjsoncpp25 librhash0 libeigen3-dev || exit 1
  for deb in *.deb; do dpkg-deb -x "$deb" root || exit 1; done
)
export PATH="$prefix/root/usr/bin:$PATH"
export LD_LIBRARY_PATH="$prefix/root/usr/lib/x86_64-linux-gnu${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
export EIGEN_INCLUDE="$prefix/root/usr/include/eigen3"
cmake --version
```

Build both providers in a new directory.

```bash
set -e
mkdir -p build
work=$(mktemp -d "$PWD/build/native-XXXXXXXX")
python3.12 -m venv "$work/host"
. "$work/host/bin/activate"
python -m pip install '.[room]' pyroomacoustics==0.10.1
CMAKE_BUILD_PARALLEL_LEVEL=5 bash tools/native/build_steam.sh "$work/steam"
export IAS_STEAM_LIBRARY="$work/steam/release/src/core/libphonon.so"
export IAS_PATHING_LIBRARY="$work/steam/libias_pathing.so"

curl -fsSL https://raw.githubusercontent.com/jlblancoc/nanoflann/v1.9.0/include/nanoflann.hpp \
  -o "$work/nanoflann.hpp"
echo "e91b910b6fcdeaefb0253d50438c519de675980cbf3374397da730dfc23bbfe7  $work/nanoflann.hpp" | sha256sum -c -
export IAS_PRA_LIBRARY="$work/libias_specular.so"
python tools/native/build_specular.py \
  --source "$work/host/lib/python3.12/site-packages/pyroomacoustics/libroom_src" \
  --eigen "${EIGEN_INCLUDE:-/usr/include/eigen3}" --nanoflann "$work" --output "$IAS_PRA_LIBRARY"
echo "850120cb90e72353a6caba2a7d8f37a9ea30e0641f453e9e661257f379e5172c  $IAS_PRA_LIBRARY" | sha256sum -c -
deactivate
```

[The Steam builder](../../../tools/native/build_steam.sh) fetches Valve
v4.8.1 at `0da18255cca520771f363ee01f100572b39a308e`, its dependency
commits and the checked ISPC archive. It builds Release/Embree with static
dependencies, then builds the pathing extension from the same object files.
It normalizes compiler paths and the unused default SOFA lookup, and drops
host-specific debug information at link time. The GCC 13 warning exception
applies only to the pinned FlatBuffers generator. All upstream patching,
compilation and integration copies stay inside the new tree.

The builder checks each complete SHA-256 against [the binding](../../../src/isaac_audio_sensors/isaac/acoustic_scene/steam.py)
and opens both native scenes. The original qualified libraries remain accepted.
For a mismatch, retain the failed build, compare compiler and linker package
revisions and repeat in a new directory with the tested toolchain. A matching
tag, API version or successful compile cannot qualify a different binary.
The bridge checksum above identifies the measured build. The runtime also
checks its native interfaces. Run [the live checks](validation-and-release.md#geometry-operating-gate)
with the exported paths. These variables select test fixtures only. In
applications pass the paths to `GeometryAcousticsConfig`.

The specular builder patches a temporary source copy and rejects unmatched anchors. Configure
`library_path` and `specular_library_path`; defaults are reflection order 3,
`max_delay_s=1`, `max_image_candidates=1_000_000`, frame size 128 and transition 32.
The explicit delay bound includes microphone response. Excessive image expansion
fails with an acoustic-proxy/order requirement; no silent truncation. Air absorption
is explicitly unavailable in this intermediate configuration.

### Native PRA transport qualification interface

The same build now additionally exposes private `ias_pra_transport_abi=1`,
`ias_pra_event_size`, `ias_pra_trace` and `ias_pra_trace_outputs`. The existing
specular ABI remains 1. This is an incident/received energy interface; pressure
construction and admission are separate from native energy capture.

`tools/native/pra_diffuse.h` defines the event layout. A surface event records
energy after absorption and before scattering, native face/plane coordinates,
travel/departure direction, traveled distance, parent event and interaction counts.
Its scattering flag describes the continuation actually sampled. Receiver events
exclude direct and pure-specular paths through the configured ISM order; higher
pure-specular and scattered paths use native finite-radius capture. Do not add
surface-event energy directly to received energy. Pressure synthesis and shared
field admission remain separate gates. Native face coordinates/indices are local
to a scene handle; the surface-field adapter maps them to authored objects.

The private `ias_pra_visibility_abi=1` / `ias_pra_segments_visible` interface uses
PRA polygon intersections for paired segments. Endpoint surface contact is allowed;
intervening opaque faces block from either side, including a partition crossed
while interpolating on a floor. `ias_pra_illumination_abi=1` / `ias_pra_illuminate`
integrates direct illumination at surface quadrature nodes using those same
native visibility, absorption and scattering coefficients. The additional
`ias_pra_projection_abi=1` / `ias_pra_departure_visible` interface constrains each
projected connection to the previous native reflector's outgoing side. Endpoint
contact tolerance must not let a short door-to-jamb flight project through the
back of the door. The check uses the native parent surface and flight direction;
IAS does not reconstruct geometric paths. `_pra.Transport` checks all private
ABIs and the event layout before borrowing a scene handle. Rebuild the bridge for
this added diffuse capability; the specular ABI and installed PRA are unchanged.

Capture uses an unbiased specular/Lambertian branch with per-band importance
weights and the incident hemisphere, with no additional `scat_ray` deposit.
All authored polygons obstruct traversal. Forward-intersection and departing-plane
checks avoid tolerance-induced backward hits or spurious immediate re-reflections
across two-sided partitions. Escaping rays can reach receivers before the horizon.
Native receiver-radius sampling is a statistical approximation, not exact point
receiver timing. Its radius convergence is not yet qualified.

Each handle owns its output; copy events and `count * band_count` energies before
the next trace. Output capacity, argument errors and event-budget exhaustion fail
explicitly and clear incomplete captures. Serialize calls on a handle; independent
handles have isolated per-thread random streams. Installed PRA and previous native
builds remain unchanged. Set `IAS_PRA_LIBRARY` when running
`tests/isaac/test_pra_transport.py` against a new extension build.

### Experimental shared PRA diffuse field

`GeometryAcousticsConfig.diffuse=PRADiffuseConfig()` adds diffuse pressure to the
same direct/specular producer. The default is `None`. It can be combined with
`nlos` on the same integer sample clock and source emissions; final gain and
mixture effects apply once. Combined diagnostics retain both component records
and report `direct+specular+diffuse+nlos`. Diagnostics report `step3_pass_with_limits`, the accepted
cube/selected-mirror diagnostic discrepancies, and the unvalidated full-room moving
pressure/observation equivalence. That property is a non-blocking known limitation,
not a PASS. The
[[decisions/robot-audition-fidelity#Step 3 full-room limitation and admission decision (2026-09-16)|admission decision]]
preserves original failed measurements, structural invariants, qualifiable controls
and binding material representative errors. This revision changes the diagnostic
status only, not synthesis, defaults or perception parameters.
The public PCM, recording, perception and Lab observation contracts are unchanged.

The first scattering interaction uses deterministic surface quadrature, including
native source/node and node/receiver visibility. Subsequent scattering and higher
or mixed specular contributions use native multibounce energy projected onto
persistent object-local surface elements. Native traversal owns every geometric
interaction. The adapter does not trace replacement paths. Specular image orders
through `reflection_order`, direct first scattering, later scattering and the
remaining specular transport are disjoint energy owners.

Surface elements own random pressure signs, temporal and directional modes.
The seed is independent of ray identities, source identifiers, microphone order
and array grouping. Geometry updates move elements with their object; source and
receiver connections update illumination, visibility and sub-bin delays. The
late specular angular density is a normalized pair of mirrored von Mises–Fisher
lobes. Motion of earlier interactions uses a first-order phase anchor; its
accuracy requires dynamic qualification. This is a statistical approximation.

Defaults are seed 0, 16384 rays, 0.25 m first-scatter spacing, 1 m tail spacing,
4 ms temporal bins, 64 directional modes and specular concentration 64. Explicit
event/node limits fail instead of silently truncating work. Independent octave
pressure modes use a partition of filter **power**, with fractional-delay/filter
energy normalization. There is no fitted room gain or receiver-radius parameter
in pressure evaluation. Diagnostics expose projected/rejected surface energy,
expected received energy and arrivals excluded by `max_delay_s`; these are
simulation diagnostics, never perception inputs.

The producer reuses receiver-clock convolution, including emission-stop tails,
fragmented PCM reads, independent array clocks and reset. This retains the
intermediate quasi-static motion approximation; it does not establish general
retarded moving-room transport. Maximum-motion observation evidence uses 2.5 ms
updates and an explicit 2 s horizon, checked against 4 s; unrestricted 10 ms
updates are not qualified. Physical/statistical and observation admission
results belong to [[experiments/geometry-acoustics-admission|the admission record]].

### Optional Steam NLOS

`GeometryAcousticsConfig.nlos=SteamNLOSConfig()` enables the native selected-route
component; `None` preserves the intermediate. Use the checked extension binary
as `library_path` alongside the separate specular binary. Use `IAS_PATHING_LIBRARY` from the
[clean build](#build-the-qualified-providers). The standalone
[relink tool](../../../tools/native/build_pathing.py) requires the matching
CMake build, object files and patched dependency tree. A direct-only binary
does not expose these interfaces.

The binding also checks the private route, probe and visibility interfaces.
Selected routes require ABI 2, which retains the original endpoint probe IDs
separately from simplified topology. The probe and visibility interfaces
each use ABI 1.

Steam generates floor probes inside the prepared static bounds, with defaults
`probe_spacing_m=1`, `probe_height_m=1.2`, `max_probes=4096`, `update_hz=100`.
The native floor grid is centered within horizontal cells. Clearance rays exclude
probes on surfaces and corners; graph baking, live path validation and capture use
the same inclusive native segment bounds (10 micrometres numerical tolerance).
This prevents both wall-endpoint shortcuts and discarded interpolation weight
from inconsistent visibility tests. Probe influence radius is at least the generation height. A bounded grid
precheck and actual retained-probe limit prevent unbounded baking. The static
graph excludes explicitly dynamic objects; every selected route is validated
against the actual live scene. This graph is candidate preparation, never an
all-open acoustic rendering. Structural changes rebake; ordinary doors reuse it.
The bridge queries the native probe tree before selecting the nearest eight
visible endpoint probes, with coordinate-based tie ordering. Steam's original
bounded lookup returns traversal order, which can omit one side of a symmetric
screen. Native interpolation weights and native path search remain unchanged.
The bake's total-path bound covers a simple path through the finite graph; the
scene diagonal bounds individual visibility edges, not accumulated bent-path
length. The producer separately enforces `max_delay_s` without truncating arrivals.
Unchanged endpoint/geometry queries reuse their selection; each native search
memoizes ordered probe-edge visibility only within that immutable scene call.
These caches preserve PCM and do not change native weights or search results.
Missing floor, unavailable endpoint coverage and native failures raise errors;
`no_selected_route` does not certify complete physical silence or diffraction coverage.

Each physical route uses emission-time source pose, reception-time microphone
pose, full polyline delay, native EQ, interpolation weight and directional gain.
Equivalent geometric/EQ representations sum their interpolation weights. Immutable
native snapshots test visibility only during the traveled portions of each epoch;
source-stop and native EQ tails drain on the same sample clock. Fixed integer-clock
route updates are independent of PCM read partitioning. Poses without a supplied
motion plan describe window start; timestamped plans reuse the common trajectory
model. No asynchronous two-gate route discovery or exact moving-boundary wave
solution is claimed.

Scene changes must be committed at their explicit simulation-time boundaries;
PCM windows can be subdivided within those geometry epochs. Unobserved past
geometry cannot be reconstructed from a later live USD pose. Structural rebaking
does not reset already-emitted routes or reuse old probe IDs as persistent identity.
When an ordinary opening reveals a route, still-retained emissions from previously
unselected intervals can use it if each segment is clear at traversal time. This
does not reassign LOS or already-assigned intervals, duplicate their contributions,
or rewrite PCM preceding discovery. Native weights/EQ at discovery remain the
bounded interpolation approximation for those previously unselected emissions.
Probe refinement measurably changes door-transition pressure; selected-route
transport qualification does not establish calibrated diffraction or converged
full-room pressure. See [[experiments/geometry-acoustics-admission|refinement evidence]].

The stream applies route delay, spreading and interpolation weight once, then
filters each carrier. Each uncached equalizer response uses a fresh native
filter because resetting gains can leave prior filter history. Pending filter samples drain on the receiver clock across
block and route changes. Reset clears them.

The final mixture retains existing PCM/observation/recording schemas. Optional
geometry diagnostics contain probe counts, rebuild counts and per-source/channel
coverage states; they are not observations. The NLOS microphone response currently
supports gain, polarity and nonnegative delay. Zero-phase microphone FIR/negative
delay is explicitly unqualified for this causal component; the intermediate keeps
its existing response support. Combined native and actual Sim/Lab controls pass
Step 4, completing bounded 08.2 propagation/integration. Kit exposes operating configuration and separate simulation diagnostics.
PCM subdivision equivalence assumes identical geometry epochs and timestamped
motion inputs. Repeating a start pose at a new timestamp without a motion plan
supplies a different trajectory, not merely another read of the same motion.

Production bindings live in the package. `tools/native/steam_paths.patch`,
`steam_probes.cpp`, `steam_visibility.cpp` and the private header/build recipe remain
maintained. Historical tool re-exports have been removed; consumers import the
package implementations.

Retained development inputs, fixtures and bounded checks are described in
`local/r10/README.md`. Historical trial outputs are no longer retained.
[[experiments/geometry-acoustics-admission|The admission record]] owns their results
and limitations; source/tests remain authoritative for executable behavior.
