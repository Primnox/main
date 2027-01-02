import numpy as np
def grade(m):
    # deeper darks and the colours back, without touching the look of the light
    l=(m*np.array([.2126,.7152,.0722],'f4')).sum(2,keepdims=True);x=np.clip(m,0,1)
    y=np.clip((l-.012)/.988,0,1);c=y**1.22;c=c*(1+.10*c*(1-c)*4);x=x*(c/np.maximum(l,1e-4))
    g=(x*np.array([.2126,.7152,.0722],'f4')).sum(2,keepdims=True);s=1.34-.22*np.clip(g,0,1);return np.clip(g+(x-g)*s,0,1)
