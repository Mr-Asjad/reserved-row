# Reserved Row

Treadmill booking for a gym, checked by a camera: did the person who booked actually turn up?

![Left: a gym camera with treadmill 1 marked occupied and treadmill 2 marked empty. Right: the same machines seen from above, calculated from the same camera.](docs/images/occupancy.jpg)

Members book two of the gym's treadmills. One ordinary camera watches them. If nobody comes, the slot is released. If someone is still running when a booking is about to start, the system sends a nudge.

## How it works

1. **Find the feet.** YOLOv8 pose finds each person, and their ankles give their position on the floor.
2. **Flatten the view.** A homography maps that point from the camera picture onto a flat plan of the floor.
3. **Pick the machine.** The point falls inside one treadmill's area, or none. A short vote over several frames stops flicker.
4. **Compare with bookings.** The nudge engine releases no-shows and warns when a machine is still busy.

## Decisions worth knowing

- **Feet, not boxes.** The first version compared each person's box with the treadmill's area. From a side angle, a runner's box spills into the next lane and both machines look busy. Feet on a flat floor plan fixed that.
- **No faces, no identities.** The gym only needs to know whether a machine is in use.
- **Nudges, never lockouts.** A camera can be wrong, so it never stops anyone using a machine.

The full reasoning is in [docs/DESIGN.md](docs/DESIGN.md).

## Numbers

| | |
|---|---|
| Speed | 31 frames per second on a laptop CPU (Intel i5-13420H, no graphics card), on a 1236x518 clip |
| Tests | 155 automated tests |

Check the speed on your own machine with `python cv-service/benchmark.py --source clip.mp4`.

## Run it

Needs Python 3.11 and Node 20 or newer.

```bash
pip install -r booking-service/requirements.txt -r cv-service/requirements.txt -r api/requirements.txt

# the app: members book at /, staff watch /floor
cd web && npm install && npm run build && cd ../api
python seed_demo.py
python -m uvicorn main:app

# the camera part, on a video file
cd ../cv-service && python run.py --source clip.mp4 --show
```

Run the tests with `python -m pytest` inside `booking-service`, `cv-service`, `integration` and `api`.

## Layout

| Folder | What it does |
|---|---|
| `booking-service/` | Bookings, and two schedulers: a simple one and an optional optimal one (OR-Tools CP-SAT) |
| `cv-service/` | Camera to "occupied" or "empty" for each machine |
| `integration/` | Joins the two: no-shows and nudges |
| `api/`, `web/` | FastAPI server, and a React app for members and staff |

## About

Built by Muhammad Asjad with AI coding tools. I set the scope, the privacy limits and the rules above. More at [mr-asjad.github.io](https://mr-asjad.github.io).
