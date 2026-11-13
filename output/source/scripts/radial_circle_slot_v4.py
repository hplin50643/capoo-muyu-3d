"""Centred circular bores through the sides of the rounded shell, millimetres.

The bore axes lie in the XY plane, so the complete cutter is exactly symmetric
about z=20.5. Each bore has a true circular R8 section normal to its axis.
"""
import numpy as np
CENTER_Z=20.5
RADIUS=8.0
ANGLE_DEG=60.0
THROAT_HALF_HEIGHT=2.3
MIN_RADIAL_Q=12.0
BLEND=1.0

def design_metadata():
    a=np.deg2rad(ANGLE_DEG);s=float(np.sin(a));c=float(np.cos(a))
    return {
        'construction':'horizontal radial circular cylinders through the shell sides',
        'centre_height_mm':CENTER_Z,
        'bore_diameter_mm':2*RADIUS,
        'outward_axes':[[-s,-c,0],[s,-c,0]],
        'axis_angle_from_front_degrees':ANGLE_DEG,
        'reference_section_radial_q_mm':48.0,
        'reference_circle_centres_mm':[[-48*s,-48*c,CENTER_Z],[48*s,-48*c,CENTER_Z]],
        'throat_height_mm':2*THROAT_HALF_HEIGHT,
        'junction_blend_parameter_mm':BLEND,
        'upper_lower_symmetry':'cut_sdf(x,y,20.5+dz) equals cut_sdf(x,y,20.5-dz)',
        'left_right_symmetry':'mirrored bore axes and symmetric zero-level cut boundary',
        'view_note':'true circular normal section; oblique views naturally appear elliptical',
    }

def _smin(a,b,k):
    h=np.maximum(k-np.abs(a-b),0)/k
    return np.minimum(a,b)-h*h*k*.25

def cut_sdf(x,y,z):
    s=np.sin(np.deg2rad(ANGLE_DEG));c=np.cos(np.deg2rad(ANGLE_DEG))
    dz=z-CENTER_Z
    # Front wedge joins the circle centres; it is capped at y=-8 internally.
    d=np.maximum(np.abs(dz)-THROAT_HALF_HEIGHT,np.maximum(c*np.abs(x)+s*y,y+8))
    for side in [-1,1]:
        q=side*s*x-c*y
        tangent=c*x+side*s*y
        bore=np.maximum(np.sqrt(tangent*tangent+dz*dz)-RADIUS,MIN_RADIAL_Q-q)
        d=_smin(d,bore,BLEND)
    return d

def rounded_radial_envelope_field(x,y,z,outer_sdf,radius=.8):
    """Joint external envelope and rounded cut, negative inside solid."""
    field=np.empty((x.shape[0],y.shape[1],z.shape[2]),dtype=np.float32)
    eps=.12
    for j in range(0,y.shape[1],20):
        Y=y[:,j:j+20,:]
        phi=outer_sdf(x,Y,z)
        gx=(outer_sdf(x+eps,Y,z)-outer_sdf(x-eps,Y,z))/(2*eps)
        gy=(outer_sdf(x,Y+eps,z)-outer_sdf(x,Y-eps,z))/(2*eps)
        gz=(outer_sdf(x,Y,z+eps)-outer_sdf(x,Y,z-eps))/(2*eps)
        a=phi/np.maximum(np.sqrt(gx*gx+gy*gy+gz*gz),.1)
        b=-cut_sdf(x,Y,z)
        u=np.maximum(a+radius,0);v=np.maximum(b+radius,0)
        field[:,j:j+20,:]=np.minimum(-radius,np.maximum(a,b))+np.sqrt(u*u+v*v)
    return field
