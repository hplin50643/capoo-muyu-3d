"""Centred circular ends and a mirror-symmetric acoustic slot, millimetres.

The construction lives in the frontal XZ plane. True circular arcs form each
end. Small circular tangent arcs join those circles to the horizontal throat.
Both lower and left contours are reflections, never independent control points.
"""
import numpy as np
from shapely.geometry import Polygon

CENTER_Z = 20.5
END_CENTER_X = 40.0
END_RADIUS = 7.0
THROAT_HEIGHT = 4.6
JUNCTION_RADIUS = 1.0


def slot_profile():
    h = THROAT_HEIGHT / 2
    r, f, c = END_RADIUS, JUNCTION_RADIUS, END_CENTER_X
    # Fillet centre is h+f above the centreline, externally tangent to R.
    run = np.sqrt((r+f)**2 - (h+f)**2)
    centre = np.array([c-run, h+f])
    contact = np.array([c, 0.]) + (centre-np.array([c, 0.]))*r/(r+f)
    fillet_end = np.arctan2(contact[1]-centre[1], contact[0]-centre[0])
    a = np.linspace(-np.pi/2, fillet_end, 65)
    upper_join = centre + f*np.column_stack([np.cos(a), np.sin(a)])
    end_angle = np.arctan2(contact[1], contact[0]-c)
    # About 311 degrees of the end remain on the exact R=7 circle.
    a = np.linspace(end_angle, -end_angle, 641)
    circle = np.column_stack([c+r*np.cos(a), r*np.sin(a)])
    lower_join = upper_join[::-1].copy()
    lower_join[:,1] *= -1
    right = np.vstack([[0., h], upper_join, circle[1:], lower_join[1:], [0., -h]])
    left = right[::-1].copy()
    left[:,0] *= -1
    points = np.vstack([right, left[1:-1]])
    points[:,1] += CENTER_Z
    profile = Polygon(points)
    assert profile.is_valid and not profile.is_empty
    return profile


def design_metadata():
    return {
        'construction_plane':'frontal XZ',
        'centre_height_mm':CENTER_Z,
        'end_circle_centres_xz_mm':[[-END_CENTER_X,CENTER_Z],[END_CENTER_X,CENTER_Z]],
        'end_circle_diameter_mm':2*END_RADIUS,
        'throat_height_mm':THROAT_HEIGHT,
        'tangent_junction_radius_mm':JUNCTION_RADIUS,
        'upper_lower_symmetry':'exact reflected construction about z=20.5 mm',
        'left_right_symmetry':'exact reflected construction about x=0 mm',
    }
