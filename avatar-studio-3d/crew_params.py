"""
Crew parameter table — Avatar Studio 3D.

Every crew member is a PARAMETER VARIANT of one parametric robot-head model
(see model_robot_head.py). Nobody here is a new character: the six heads are
the crew from Kevin's photo / the Harness logo, described as numbers.

Units are Blender metres-ish (head width = 2.0). All proportions were read off
the reference images in ~/workspace/the-harness/dashboards/assets/mascots/.

Antenna types: "ball" is implemented. "dish", "triple-ball", "ring", "knob"
are recorded here from the lineup so the variants are specified; the builder
raises for them until each is modelled (ball ships first, per the proof run).
"""

# Shared body plan — the TV-head every crew member shares.
BASE = dict(
    head_width=2.0,
    head_height=1.76,
    head_depth=0.92,
    head_corner_radius=0.34,      # the big soft rounded-square corners
    shell_roughness=0.22,         # glossy toy-plastic shell
    shell_clearcoat=0.6,
    # face screen
    screen_width=1.44,
    screen_height=1.34,
    screen_corner_radius=0.22,
    screen_recess=0.03,           # how far the screen sits proud of the shell front
    screen_color=(0.016, 0.019, 0.027, 1.0),   # near-black blue-charcoal
    grid_cells_x=30,
    grid_cells_y=27,
    grid_line_color=(0.13, 0.15, 0.19, 1.0),
    # eyes — plain glowing rectangles on the blue manager (crew-3)
    eye_width=0.19,
    eye_height=0.28,
    eye_gap=0.46,                 # centre-to-centre spacing
    eye_raise=0.04,               # eyes sit a touch above screen centre
    eye_color=(1.0, 1.0, 1.0, 1.0),
    eye_emission=7.0,
    eye_corner_radius=0.045,
    # ear knobs
    ear_radius=0.11,
    ear_thickness=0.07,
    # bezel screws (the two little dots under the screen corners)
    screw_radius=0.026,
    screw_color=(0.05, 0.06, 0.09, 1.0),
    # antenna stem (shared by ball/dish/knob variants)
    stem_radius=0.022,
    stem_height=0.30,
    stem_color=(0.75, 0.77, 0.82, 1.0),       # brushed silver
    stem_metallic=0.9,
)

CREW = {
    # crew-3 — THE BLUE MANAGER (AgencyLead's blue guy). Proof-run subject.
    "blue-manager": dict(
        shell_color=(0.11, 0.24, 0.78, 1.0),  # deep royal blue (sRGB)
        ear_color=(0.706, 0.714, 0.878, 1.0),    # pale lavender knobs (sRGB)
        antenna="ball",
        ball_radius=0.115,
        ball_color=(0.96, 0.96, 0.98, 1.0),   # glossy white ball
        eye_style="rect",
    ),
    # The rest of the lineup, specified from crew-lineup-nobg.png so they can
    # be modelled by changing parameters only. Antenna builders for these are
    # the next studio task; colours/eyes are already the real ones.
    "crew-1-teal": dict(
        shell_color=(0.05, 0.48, 0.44, 1.0),
        ear_color=(0.05, 0.48, 0.44, 1.0),
        antenna="triple-ball",                # three ball stalks, angry eyes
        eye_style="angry",
    ),
    "crew-2-orange": dict(
        shell_color=(0.90, 0.52, 0.08, 1.0),
        ear_color=(0.90, 0.52, 0.08, 1.0),
        antenna="dish",                       # satellite dish, sparkle eyes
        eye_style="sparkle",
        head_shape="round",
    ),
    "crew-4-purple": dict(
        shell_color=(0.36, 0.34, 0.42, 1.0),
        ear_color=(0.36, 0.34, 0.42, 1.0),
        antenna="none-tab",                   # flat side tabs, sparkle eyes
        eye_style="sparkle",
    ),
    "crew-5-red": dict(
        shell_color=(0.83, 0.22, 0.16, 1.0),
        ear_color=(0.83, 0.22, 0.16, 1.0),
        antenna="knob",                       # single red knob stalk, angry eyes
        eye_style="angry",
    ),
    "crew-6-silver": dict(
        shell_color=(0.78, 0.79, 0.83, 1.0),
        ear_color=(0.78, 0.79, 0.83, 1.0),
        antenna="ring",                       # ring on a post, plain rect eyes
        eye_style="rect",
    ),
}


def get_params(member: str) -> dict:
    """Merged parameter dict for one crew member."""
    if member not in CREW:
        raise KeyError(f"unknown crew member {member!r}; known: {sorted(CREW)}")
    params = dict(BASE)
    params.update(CREW[member])
    params["member"] = member
    return params
