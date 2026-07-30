# Revision workflow

Every completed generation creates a new `DesignRevision`. On a Revision page,
the follow-up form submits `project_id`, the exact `parent_revision_id`, prompt,
quality, and requested outputs. The API verifies that the parent belongs to the
same project. `JobRunner` records that selected parent rather than overwriting
or mutating it.

Examples include “Make the horns larger”, “Use warmer lighting”, and “Make the
lamp shade wider”. Prior revisions and artifacts remain immutable and
downloadable.

