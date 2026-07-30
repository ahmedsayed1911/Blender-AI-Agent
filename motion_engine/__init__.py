"""Semantic articulated motion.

Motion is authored against the articulation regions produced in Milestone 16
Gate A, evaluated by pure-Python forward kinematics, validated against
deterministic contact and joint metrics, and only then compiled into the
existing controlled Blender animation path. No bpy here, and no arbitrary
data paths, F-curves, drivers or constraints anywhere downstream.
"""

from .clips import (
    build_arm_action, build_idle, build_reference_action, build_walk,
    build_wing_flap,
)
from .compiler import (
    MotionOperation, compile_motion_operations, compile_video_operation,
)
from .easing import POLICIES, ease, phase_progress
from .kinematics import JointHierarchy, decompose, matrix_to_euler
from .models import (
    MAX_CLIP_FRAMES, MAX_JOINT_DEGREES, BakedMotion, ChainMotion,
    ChannelKind, ContactEvent, ContactMetric, Interpolation, MotionChannel,
    MotionClipSpecification, MotionKey, MotionPhase, MotionValidationReport,
    ObjectTransformTrack, PhaseKind, RootMotion, RootMotionKind,
    SecondaryMotionPolicy, SmoothnessMetric,
)
from .presentation import (
    build_architecture_cinematic, build_prop_cinematic, build_vehicle_flight,
)
from .repair import extract_root_curve, measure_stride, repair_locomotion
from .sampler import bake_clip, build_pose
from .sequencer import MotionSequence, SequenceEntry, sequence_clips
from .validation import measure_contacts, measure_smoothness, validate_motion

__all__ = [
    "MAX_CLIP_FRAMES", "MAX_JOINT_DEGREES", "BakedMotion", "ChainMotion",
    "ChannelKind", "ContactEvent", "ContactMetric", "Interpolation",
    "JointHierarchy", "MotionChannel", "MotionClipSpecification", "MotionKey",
    "MotionOperation", "MotionPhase", "MotionSequence",
    "MotionValidationReport", "ObjectTransformTrack", "POLICIES", "PhaseKind",
    "RootMotion", "RootMotionKind", "SecondaryMotionPolicy", "SequenceEntry",
    "SmoothnessMetric", "bake_clip", "build_architecture_cinematic",
    "build_arm_action", "build_idle", "build_pose", "build_prop_cinematic",
    "build_reference_action", "build_vehicle_flight", "build_walk",
    "build_wing_flap", "compile_motion_operations", "compile_video_operation",
    "decompose", "ease", "extract_root_curve", "matrix_to_euler",
    "measure_contacts", "measure_smoothness", "measure_stride",
    "phase_progress", "repair_locomotion", "sequence_clips", "validate_motion",
]
