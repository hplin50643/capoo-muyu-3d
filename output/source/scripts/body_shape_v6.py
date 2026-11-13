"""Rounded, bilateral ear roots guided by the third product photograph."""
import numpy as np
from body_shape_v2 import ellipsoid, smooth_union, inner_sdf

EAR_CENTRE_X = 25.0
EAR_CENTRE_Z = 68.0
EAR_AXES = (20.0, 17.0, 27.0)

def outer_sdf(x, y, z):
    body = ellipsoid(x, y, z, (0, 0, 34),
                     (50, 46, np.where(z >= 34, 49, 45)), 2.12)
    left = ellipsoid(x, y, z, (-EAR_CENTRE_X, 0, EAR_CENTRE_Z), EAR_AXES)
    right = ellipsoid(x, y, z, (EAR_CENTRE_X, 0, EAR_CENTRE_Z), EAR_AXES)
    # Blend more broadly on the outer shoulders to remove the straight ear
    # columns and avoid an inward neck. Keep the central ear/forehead bulges.
    t = np.clip((np.abs(x) - 30.0) / 12.0, 0.0, 1.0)
    blend = 5.0 + 7.0 * t * t * (3.0 - 2.0 * t)
    return smooth_union(body, np.minimum(left, right), blend)

def design_metadata():
    return {
        'revision': 'v6_rounded_ear_roots',
        'reference': 'YSSRYEWcO19LNrIcAUo_m.webp',
        'construction': 'ellipsoidal ears with wider lateral shoulder blending',
        'ear_centres_mm': [[-25, 0, 68], [25, 0, 68]],
        'ear_axes_mm': list(EAR_AXES),
        'central_blend_parameter_mm': 5.0,
        'lateral_blend_parameter_mm': 12.0,
        'blend_transition_abs_x_mm': [30.0, 42.0],
        'blend_note': 'implicit-field blend parameters, not constant physical fillet radii',
        'nominal_width_mm': 100.0,
        'nominal_top_z_mm': 95.0,
        'symmetry_plane': 'x=0',
        'inner_chamber': 'unchanged v5 inner ellipsoid and floor',
    }
