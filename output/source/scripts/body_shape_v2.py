"""Rounded photo-guided body with broad, softly tapered ears (millimetres)."""
import numpy as np
from scipy.interpolate import PchipInterpolator

BODY_CENTER=(0.0,0.0,34.0)
BODY_AXES=(50.0,46.0,45.0)
BODY_POWER=2.12

def ellipsoid(x,y,z,center,axes,p=2.0):
    return ((np.abs((x-center[0])/axes[0])**p+np.abs((y-center[1])/axes[1])**p+np.abs((z-center[2])/axes[2])**p)**(1/p)-1)*np.minimum(min(axes[0],axes[1]),axes[2])

def smooth_union(a,b,k):
    h=np.maximum(k-np.abs(a-b),0)/k
    return np.minimum(a,b)-h*h*k*.25

def rounded_taper(x,y,z,side):
    # Curved radius profile, rather than a conical straight taper. Interpolating
    # squared radius gives a rounded apex and continuously bulging flanks.
    zs=np.array([30,40,50,55,65,75,83,89,93,95],dtype=float)
    rs=np.array([0,25.4,24.4,23.6,22.0,19.5,16.0,11.5,6.5,0],dtype=float)
    zz=np.clip(z,30,95)
    radius=np.sqrt(np.maximum(PchipInterpolator(zs,rs*rs)(zz),0))
    cx=PchipInterpolator(zs,[24,24,24.5,25,26,27,27.5,28,28,28])(zz)*side
    cy=PchipInterpolator(zs,[-1,-2,-2,-2,-1,-1,0,0.5,1,1])(zz)
    radial=np.sqrt((x-cx)**2+((y-cy)/.85)**2)
    return np.maximum(radial-radius,np.maximum(30-z,z-95))

def outer_sdf(x,y,z):
    a=ellipsoid(x,y,z,BODY_CENTER,(50,46,np.where(z>=34,49,45)),BODY_POWER)
    for side in [-1,1]:a=smooth_union(a,rounded_taper(x,y,z,side),1.2)
    return a

def inner_sdf(x,y,z):
    return ellipsoid(x,y,z,BODY_CENTER,(46,42,np.where(z>=34,45,41)),BODY_POWER)
