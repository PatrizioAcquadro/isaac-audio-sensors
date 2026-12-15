"""Public recording and dataset contracts."""

from isaac_audio_sensors.recording._records import DatasetLayoutError
from isaac_audio_sensors.recording.async_recorder import (
    AsyncSessionRecorder,
    RecordingStats,
)
from isaac_audio_sensors.recording.flac import export_session_flac
from isaac_audio_sensors.recording.learning import (
    LearningDataset,
    LearningSample,
    collate_learning_samples,
)
from isaac_audio_sensors.recording.loader import LoadedFrame, SessionDataset
from isaac_audio_sensors.recording.manifest import (
    AudioDatasetManifest,
    CreationProvenance,
    DeviceProvenance,
)
from isaac_audio_sensors.recording.recorder import (
    AppendFrameResult,
    SessionRecorder,
    SessionRecorderError,
)
from isaac_audio_sensors.recording.replay import ReplayEvent, replay_session
from isaac_audio_sensors.recording.serialization import (
    manifest_from_dict,
    manifest_to_dict,
    read_dataset_manifest,
    write_dataset_manifest,
)
from isaac_audio_sensors.recording.simulation import simulate_dataset_frame
from isaac_audio_sensors.recording.splits import (
    DatasetSplitError,
    SplitPlan,
    apply_split_plan,
    build_split_plan,
    read_split_plan,
    write_split_plan,
)
from isaac_audio_sensors.recording.statistics import Statistics
from isaac_audio_sensors.recording.truth import AnnotationRecord, FrameTruth, TruthEvent
from isaac_audio_sensors.recording.validate import (
    Finding,
    ValidationReport,
    validate_dataset,
)

__all__ = [
    "AnnotationRecord",
    "AppendFrameResult",
    "AsyncSessionRecorder",
    "AudioDatasetManifest",
    "CreationProvenance",
    "DatasetLayoutError",
    "DatasetSplitError",
    "DeviceProvenance",
    "Finding",
    "FrameTruth",
    "LearningDataset",
    "LearningSample",
    "LoadedFrame",
    "RecordingStats",
    "ReplayEvent",
    "SessionDataset",
    "SessionRecorder",
    "SessionRecorderError",
    "SplitPlan",
    "Statistics",
    "TruthEvent",
    "ValidationReport",
    "apply_split_plan",
    "build_split_plan",
    "collate_learning_samples",
    "export_session_flac",
    "manifest_from_dict",
    "manifest_to_dict",
    "read_dataset_manifest",
    "read_split_plan",
    "replay_session",
    "simulate_dataset_frame",
    "validate_dataset",
    "write_dataset_manifest",
    "write_split_plan",
]
