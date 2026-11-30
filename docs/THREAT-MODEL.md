# Threat model and limits

Protected boundaries are request validation, source/method identity, bounded execution, cancellation/publication races and owned-process cleanup. This is a local portfolio qualification tool, not a robot safety system.

The API accepts only a closed scenario/planner enum and two finite coordinate pairs in [-3,3]. Start points require at least 0.20 m blocked-cell clearance. Clients cannot upload executable code, Docker flags, shell commands, ROS addresses or arbitrary filesystem paths. JSON bodies are capped at 16 KiB with duplicate/trailing/nonfinite rejection; mutating requests require the local Host/origin and custom header. Responses use a static asset allowlist and restrictive content policy. Eight concurrent HTTP handlers are permitted.

SQLite transactions protect admitted identities and revisioned state changes. Completed evidence is digest checked on read; the source map must match. The publication gate checks native exit, resource/isolation settings, effective parameters and exact event binding before independent numerical verification. A local administrator who edits both trusted source and evidence is outside this boundary; hashes are integrity links, not digital attestations.

A run gets a private name, exact owner/run labels, no network, no host credentials/devices, a read-only root/source and one owned writable output directory. Cleanup verifies those labels before acting. A task-specific local lock excludes another project executor, but it cannot coordinate unrelated programs using different workspaces or a hostile Docker administrator.

Simulation assumptions exclude sensor error, localization uncertainty, wheel slip, acceleration dynamics, moving obstacles and actual hardware. Clearance is proven only for the declared circular authored trajectory on the fixed map. There is no certification, physical stopping-distance guarantee, attack-surface audit of ROS/Docker or production uptime claim.
