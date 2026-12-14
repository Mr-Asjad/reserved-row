# Design notes

Why Reserved Row works the way it does. The code refers to these sections by name.

## Summary

A gym has 6 treadmills, and 2 of them can be booked. A camera watches those 2 and compares live
occupancy with the active booking, to catch no-shows and machines that are still in use.

## Core Product Decisions

- Only 2 machines are reservable. The other 4 are out of scope entirely.
- No facial recognition and no persistent identity database. Occupancy detection only —
  "is a person present in zone X," nothing more. This is a deliberate privacy/scope choice.
- Enforcement is soft only: notifications/nudges, never automatic machine lockout.
- CP-SAT (Google OR-Tools) is used for slot scheduling but must be **configurable/optional** —
  see "CP-SAT Toggle" below. The system must work correctly with a simple interval-overlap
  scheduler when CP-SAT is disabled.

## Zone Detection Approach

Early implementation used raw bounding-box overlap against camera-pixel zone rectangles. This
**breaks at side camera angles**: a person's full bbox (head/torso/outstretched arms) can spill
into a neighboring treadmill's zone even though their feet never left their own machine, causing
both zones to falsely read as occupied. Bbox-overlap tests pixel-rectangle intersection, which
has nothing to do with physical floor position — it is the wrong signal.

The correct approach, in order of what actually determines occupancy:

1. **Anchor point = feet, not the whole bbox.** Run a pose model (YOLOv8-pose) and use the
   midpoint of the left/right ankle keypoints (COCO indices 15/16) as the person's position.
   If ankle keypoints have low confidence (common once someone's on a treadmill — the console/
   frame occludes feet from a side angle), fall back to the hip-midpoint (keypoints 11/12) with
   a fixed vertical offset, calibrated once from frames where both ankle and hip were visible.
2. **Project that point through a homography, not raw camera pixels.** Calibrate a one-time
   homography (`cv2.findHomography`) mapping 4 known camera-pixel points (e.g. treadmill mat
   corners or floor tape markers) to their real-world top-down floor coordinates. Transform the
   ankle/hip anchor point through this homography before doing any zone test. This removes the
   camera-angle distortion that caused the original bug — zone rectangles should be defined in
   floor coordinates in `zones.py`, not camera-pixel coordinates.
3. **Point-in-rectangle test in floor space**, not bbox-IoU. Once the anchor point is in floor
   coordinates, "which treadmill is this person on" is a trivial point-in-rectangle check.
4. **Temporal smoothing on zone assignment.** Points near a zone boundary (e.g. reaching for a
   water bottle between machines) will flicker frame-to-frame. Require the same zone assignment
   to persist for N consecutive frames (or majority vote over a short rolling window) before
   flipping the occupancy state. Keep N configurable, not hardcoded.

## CP-SAT Toggle

CP-SAT is used only for the "suggest optimal/earliest slot across both machines" feature. It is
NOT required for core booking (no-overlap enforcement works fine with simple interval checks).

- `config.py` should expose `SCHEDULER_MODE` (env var or config value): `"simple"` (default) or
  `"cpsat"`.
- When `"simple"`: slot suggestion just linearly scans both machines' timelines for the earliest
  open slot of the requested duration.
- When `"cpsat"`: use OR-Tools CP-SAT to solve for optimal slot assignment (e.g. when multiple
  pending requests exist and we want to minimize total wait time across members, not just
  greedily assign each in order).
- Both modes must produce a *valid* (non-overlapping) schedule. CP-SAT mode is allowed to
  produce a *better* (more optimal) one — that's the point of having it as a togglable step-up.
- Do not let CP-SAT-specific code leak into `models.py`, the CV service, the API, or the
  frontend — it should be swappable without touching anything else.

## Architecture

```
booking-service/      # booking data model, interval logic, optional CP-SAT solver
  ├── models.py        # Booking, Machine, Member data classes
  ├── scheduler.py      # simple interval-overlap scheduler (default)
  ├── cpsat_scheduler.py # CP-SAT-based optimal slot suggestion (optional)
  └── config.py         # SCHEDULER_MODE = "simple" | "cpsat"

cv-service/            # camera-based occupancy detection
  ├── detector.py       # YOLO pose model, extracts ankle keypoints per detected person
  ├── tracker.py        # lightweight tracker (ByteTrack or simple centroid tracker)
  ├── homography.py     # camera-pixel -> top-down floor-plane calibration + point projection
  └── zones.py          # zone definitions as floor-plane rectangles (NOT camera-pixel boxes)

integration/            # the closed loop
  ├── nudge_engine.py    # compares live occupancy vs active bookings, fires nudge/no-show events
  └── occupancy.py       # replays the CV zone-state JSONL into {machine_id: occupied}

api/                    # FastAPI HTTP layer over booking-service + integration
  ├── main.py           # REST + SSE; one BookingService + one NudgeEngine on app.state
  ├── slots.py          # member booking-grid logic
  └── verdict.py        # pure per-machine verdict rules (was dashboard/view.py)

web/                    # member + staff frontend — Vite + React + TS, hand-rolled CSS
  └── src/routes/{book,floor}.tsx   # /  (member grid)   and   /floor  (staff live view)
```

Keep these as separate, independently testable modules. The CV service should be runnable and
testable with zero dependency on the booking service, and vice versa — they only meet in
`integration/nudge_engine.py` (and above it, `api/`). The frontend talks only to `api/`.

## Phases

1. Booking data model and the simple interval scheduler
2. Reservation screen
3. Camera occupancy detection
4. Nudge engine, which joins bookings and occupancy
5. Optional CP-SAT scheduler
6. Live staff view

## Out of Scope

- Facial recognition or any persistent per-person identity system
- Automatic machine lockout / hardware actuation
- More than 2 reservable machines
- Multi-machine "routine" scheduling (e.g. booking a sequence of different machine types)
- Payment/membership-tier billing logic
