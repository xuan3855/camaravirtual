"""Cabeza gris con expresiones (shape keys con los nombres de MediaPipe / ARKit).

Uso: python3 cabeza.py salida_dir
Genera: cabeza.blend y cabeza.json (malla compacta para la app).
Cabeza mirando a -Y, z arriba, metros. Su izquierda es +X (Left = lado del sujeto).
"""
import sys, os, json, math, base64
import numpy as np
import bpy

OUT = sys.argv[1] if len(sys.argv) > 1 else '.'
os.makedirs(OUT, exist_ok=True)

def g(*a):          # gaussiana en varias variables ya normalizadas
    return np.exp(-0.5 * sum(x * x for x in a))
def sm(e0, e1, x):  # smoothstep
    t = np.clip((x - e0) / (e1 - e0), 0, 1); return t * t * (3 - 2 * t)

ZM = -0.040   # línea de la boca
# ---------------- piel: superficie paramétrica ----------------
NT, NP = 112, 96
s = np.linspace(-1, 1, NT, endpoint=False)
TH = np.pi * np.sign(s) * np.abs(s) ** 1.45                 # más densa adelante
u = np.linspace(0, 1, NP)
PH = -1.25 + u * (np.pi / 2 + 1.25)                          # de abajo (cuello) al tope
PH[-1] = np.pi / 2
# fila de la boca exacta
jm = int(np.argmin(np.abs(np.sin(PH) * 0.118 - ZM)))
PH[jm] = math.asin(ZM / 0.118)
T, P = np.meshgrid(TH, PH)                                    # [NP, NT]
X = np.sin(T) * np.cos(P) * 0.078
Y = -np.cos(T) * np.cos(P) * 0.100 + 0.004
Z = np.sin(P) * 0.118
front = np.clip(np.cos(T), 0, 1) ** 1.5
ax = np.abs(X)
# mandíbula y mentón más angostos, cara más plana
X *= 1 - 0.17 * sm(0, 0.11, -Z) * (0.4 + 0.6 * np.clip(np.cos(T), 0, 1))
Y += front * 0.010 * sm(-0.02, 0.06, Z) * np.cos(P) ** 0.5     # frente menos bulbosa
X *= 1 + 0.07 * sm(-0.01, 0.07, Z) * np.cos(P) ** 0.3          # cráneo más ancho
Z = np.where(Z > 0, Z * 0.94, Z)
Y -= np.clip(-np.cos(T), 0, 1) * 0.012 * sm(-0.05, 0.05, Z) * np.cos(P) ** 0.5  # nuca
# rasgos (se empujan hacia -Y)
nz = np.clip((0.036 - Z) / 0.044, 0, 1)                       # 0 en el entrecejo, 1 en la punta
nose = 0.027 * (0.25 + 0.75 * nz ** 1.3) * g(X / (0.007 + 0.006 * nz)) * sm(-0.020, -0.006, Z) * (Z < 0.040)
d = np.zeros_like(Y)
d += nose
d += -0.011 * (g((X - 0.032) / 0.015, (Z - 0.021) / 0.011) + g((X + 0.032) / 0.015, (Z - 0.021) / 0.011))
d += 0.007 * g((Z - 0.041) / 0.007) * sm(0.062, 0.035, ax)
d += 0.007 * g((ax - 0.046) / 0.014, (Z + 0.004) / 0.014)
d += 0.0075 * g(X / 0.021, (Z + 0.032) / 0.0055) + 0.0068 * g(X / 0.019, (Z + 0.049) / 0.0065)
d += -0.004 * g((ax - 0.026) / 0.004, (Z - ZM) / 0.004)
d += -0.0025 * g((Z - ZM) / 0.0018) * sm(0.03, 0.012, ax)
d += 0.009 * g(X / 0.017, (Z + 0.086) / 0.012) - 0.004 * g(X / 0.02, (Z + 0.066) / 0.005)
d += -0.005 * g(X / 0.006, (Z + 0.020) / 0.006) * 0                 # (philtrum, apagado)
Y -= d * front
# cuello: abajo se cierra en cilindro
neck = sm(-0.07, -0.118, Z)
r_neck = 0.050
ang = np.arctan2(X, -Y + 0.012)
X = X * (1 - neck) + np.sin(ang) * r_neck * neck
Y = Y * (1 - neck) + (-np.cos(ang) * r_neck * 0.95 + 0.012) * neck
Z = np.where(neck > 0.98, np.minimum(Z, -0.118) - (1 - u[:, None]) * 0.06, Z)

V = np.stack([X, Y, Z], -1)                                   # [NP, NT, 3]
skin = V.reshape(-1, 3)
idx = np.arange(NP * NT).reshape(NP, NT)
# boca: duplicar los vértices de la fila de la boca en la parte delantera
mouth_cols = [i for i in range(NT) if abs(TH[i]) < 0.36 and abs(skin[idx[jm, i], 0]) < 0.0255]
mouth_cols = mouth_cols[1:-1]                                 # las comisuras quedan unidas
dup = {}
extra = []
for i in mouth_cols:
    dup[i] = len(skin) + len(extra); extra.append(skin[idx[jm, i]].copy())
skin = np.vstack([skin, np.array(extra)]) if extra else skin
faces = []
for j in range(NP - 1):
    for i in range(NT):
        i2 = (i + 1) % NT
        a, b, c, e = idx[j, i], idx[j, i2], idx[j + 1, i2], idx[j + 1, i]
        if j + 1 == jm:                                       # fila de abajo de la boca usa los duplicados
            c = dup.get(i2, c); e = dup.get(i, e)
        faces.append((a, b, c, e))
nskin = len(skin)
lower_lip = np.zeros(nskin, bool); lower_lip[list(dup.values())] = True
rowz = np.full(nskin, -1); rowz[:NP * NT] = np.repeat(np.arange(NP), NT); rowz[list(dup.values())] = jm
below = (rowz < jm) | lower_lip                                # pertenece a la parte de abajo

parts = [('piel', skin, faces)]

def surf_y(x, z):   # y de la piel en (x,z), adelante
    sel = (np.abs(skin[:, 0] - x) < 0.004) & (np.abs(skin[:, 2] - z) < 0.004) & (skin[:, 1] < 0)
    return skin[sel, 1].min()

def sphere(c, r, nu=20, nv=14, sx=1, sy=1, sz=1, th0=0, th1=math.pi):
    vs, fs = [], []
    for j in range(nv + 1):
        th = th0 + (th1 - th0) * j / nv
        for i in range(nu):
            p = 2 * math.pi * i / nu
            vs.append((c[0] + r * sx * math.sin(th) * math.cos(p), c[1] + r * sy * math.sin(th) * math.sin(p), c[2] + r * sz * math.cos(th)))
    for j in range(nv):
        for i in range(nu):
            i2 = (i + 1) % nu
            fs.append((j * nu + i, j * nu + i2, (j + 1) * nu + i2, (j + 1) * nu + i))
    return np.array(vs), fs

def shell(c, r, th0, th1, nu=24, nv=8):     # casquete de esfera alrededor del eje Y (mira a -Y)
    vs, fs = [], []
    for j in range(nv + 1):
        th = th0 + (th1 - th0) * j / nv     # ángulo desde +Z hacia -Y... se usa como polar desde +Z
        for i in range(nu + 1):
            p = math.pi * 0.55 + 0.9 * math.pi * i / nu    # solo la mitad de adelante (y < 0)
            vs.append((c[0] + r * math.sin(th) * math.sin(p), c[1] + r * math.sin(th) * math.cos(p) * 1, c[2] + r * math.cos(th)))
    for j in range(nv):
        for i in range(nu):
            a = j * (nu + 1) + i
            fs.append((a, a + 1, a + nu + 2, a + nu + 1))
    return np.array(vs), fs

EYES = {}
for side, sx in (('L', 1), ('R', -1)):
    ex, ez = 0.032 * sx, 0.021
    ey = surf_y(ex, ez) + 0.0035 + 0.0125 - 0.006
    c = (ex, ey, ez); EYES[side] = c
    v, f = sphere(c, 0.0125); parts.append((f'ojo{side}', v, f))
    v, f = sphere((ex, ey - 0.0105, ez), 0.0052, 16, 8, 1, 0.45, 1); parts.append((f'iris{side}', v, f))
    v, f = shell(c, 0.0136, 0.0, 1.05); parts.append((f'parpado{side}', v, f))
    v, f = shell(c, 0.0134, 2.05, math.pi * 0.98); parts.append((f'parpinf{side}', v, f))
    v, f = sphere((0.079 * sx, 0.014, 0.008), 0.027, 16, 10, 0.28, 0.5, 1.0); parts.append((f'oreja{side}', v, f))

ym = surf_y(0, ZM)
FS = skin[skin[:, 1] < -0.02]
def behind(v, gap, kk=4):          # empuja hacia atrás lo que asome por delante de la piel
    v = v.copy()
    for k in range(len(v)):
        dd = (FS[:, 0] - v[k, 0]) ** 2 + (FS[:, 2] - v[k, 2]) ** 2
        near = FS[np.argsort(dd)[:kk]]
        v[k, 1] = max(v[k, 1], near[:, 1].max() + gap)
    return v
v, f = sphere((0, ym + 0.036, ZM - 0.004), 0.024, 20, 12, 1.0, 0.7, 0.62); parts.append(('boca', behind(v, 0.004), f))
def teeth(zc, h, name):
    vs, fs = [], []; R = 0.026; cy = ym + 0.031; n = 14
    for k in range(n + 1):
        a = -1.05 + 2.1 * k / n
        for zz in (zc - h / 2, zc + h / 2):
            vs.append((R * math.sin(a), cy - R * math.cos(a), zz))
    for k in range(n):
        a = 2 * k; fs.append((a, a + 2, a + 3, a + 1))
    parts.append((name, behind(np.array(vs), 0.0015, 1), fs))
teeth(ZM + 0.0048, 0.0085, 'dientes_sup'); teeth(ZM - 0.0062, 0.0075, 'dientes_inf')
# hombros
v, f = sphere((0, 0.018, -0.205), 0.2, 32, 16, 1.0, 0.42, 0.40, 0.0, math.pi * 0.5); parts.append(('hombros', v, f))

# ---------------- unir ----------------
allv, allf, rng, mat_of = [], [], {}, []
MATS = {'piel': 0, 'oreja': 0, 'hombros': 0, 'parpado': 0, 'parpinf': 0, 'ojo': 1, 'dientes': 1, 'iris': 2, 'boca': 2}
off = 0
for name, v, f in parts:
    rng[name] = (off, off + len(v)); allv.append(v)
    m = next(MATS[k] for k in MATS if name.startswith(k))
    for q in f:
        allf.append(tuple(i + off for i in q)); mat_of.append(m)
    off += len(v)
BASE = np.vstack(allv).astype(np.float64)
NV = len(BASE)
def mask(*names):
    m = np.zeros(NV, bool)
    for n in names:
        a, b = rng[n]; m[a:b] = True
    return m
SK = mask('piel'); sk = BASE[:, :]
x, y, z = BASE[:, 0], BASE[:, 1], BASE[:, 2]
frontw = np.clip(-y / 0.08, 0, 1) * SK

def rot(pts, c, axis, ang):
    c = np.array(c); a = np.array(axis, float); a /= np.linalg.norm(a)
    p = pts - c; ca, sa = math.cos(ang), math.sin(ang)
    return p * ca + np.cross(a, p) * sa + np.outer(p @ a, a) * (1 - ca) + c

KEYS = {}
def key(name, delta):
    KEYS[name] = delta.astype(np.float32)

# --- mandíbula ---
hinge = (0, 0.035, -0.002)
jw = np.zeros(NV)
lowmask = np.zeros(NV, bool); lowmask[:nskin] = below
side_fade = sm(0.085, 0.045, np.abs(x)) * sm(0.03, -0.02, y)
jw[:nskin] = (lowmask[:nskin] * side_fade[:nskin]) * sm(-0.150, -0.105, z[:nskin])
# las comisuras y el labio de arriba casi no se mueven
jw[mask('dientes_inf')] = 1
bm = mask('boca'); jw[bm] = sm(ZM - 0.002, ZM - 0.016, z[bm])
jw[:nskin] *= sm(0.012, -0.055, y[:nskin]) * 0.85 + 0.15 * (z[:nskin] > -0.10)
def jaw_delta(ang, shift=(0, 0, 0)):
    moved = rot(BASE, hinge, (1, 0, 0), ang) + np.array(shift)
    return (moved - BASE) * jw[:, None]
key('jawOpen', jaw_delta(math.radians(22)))
key('jawForward', jaw_delta(0, (0, -0.007, 0)))
key('jawLeft', jaw_delta(0, (0.008, 0, 0)))
key('jawRight', jaw_delta(0, (-0.008, 0, 0)))
lips = SK * g(x / 0.03, (z - ZM) / 0.016) * np.clip(-y / 0.06, 0, 1)
upper = lips * (~lowmask); lower = lips * lowmask
for side, sx in (('Left', 1), ('Right', -1)):
    cx = 0.025 * sx
    corner = SK * g((x - cx) / 0.011, (z - ZM) / 0.011) * (y < 0)
    cheek = SK * g((x - 0.040 * sx) / 0.016, (z + 0.008) / 0.014) * (y < 0)
    key(f'mouthSmile{side}', corner[:, None] * np.array([0.006 * sx, 0.007, 0.007]) + cheek[:, None] * np.array([0.001 * sx, -0.002, 0.004]))
    key(f'mouthFrown{side}', corner[:, None] * np.array([0.001 * sx, 0.001, -0.008]))
    key(f'mouthStretch{side}', corner[:, None] * np.array([0.007 * sx, 0.003, -0.003]))
    key(f'mouthDimple{side}', corner[:, None] * np.array([0.002 * sx, 0.004, 0.0]))
    key(f'mouthPress{side}', (upper - lower)[:, None] * np.array([0, 0, -0.0015]) * (x * sx > -0.005)[:, None])
    half = (x * sx > -0.004)
    key(f'mouthUpperUp{side}', (upper * half)[:, None] * np.array([0, -0.001, 0.0045]) + SK[:, None] * g((x - 0.012 * sx) / 0.01, (z + 0.012) / 0.01)[:, None] * np.array([0, 0, 0.002]))
    key(f'mouthLowerDown{side}', (lower * half)[:, None] * np.array([0, -0.001, -0.005]))
    key(f'noseSneer{side}', SK[:, None] * g((x - 0.010 * sx) / 0.007, (z + 0.004) / 0.010)[:, None] * np.array([0.001 * sx, 0.0, 0.004]))
    key(f'cheekSquint{side}', cheek[:, None] * np.array([0, -0.001, 0.004]))
    bx = 0.032 * sx
    brow_in = SK * g((x - 0.014 * sx) / 0.011, (z - 0.040) / 0.012) * (x * sx > -0.004)
    brow_all = SK * g((x - bx) / 0.022, (z - 0.040) / 0.011)
    brow_out = SK * g((x - 0.050 * sx) / 0.012, (z - 0.038) / 0.012)
    key(f'browDown{side}', brow_all[:, None] * np.array([-0.002 * sx, -0.001, -0.005]))
    key(f'browOuterUp{side}', brow_out[:, None] * np.array([0, 0, 0.006]))
    KEYS.setdefault('_browInner', np.zeros((NV, 3), np.float32)); KEYS['_browInner'] += (brow_in[:, None] * np.array([0, 0, 0.006])).astype(np.float32)
    # ojos
    e = EYES[side[0]]
    lid = mask(f'parpado{side[0]}'); lidl = mask(f'parpinf{side[0]}'); ball = mask(f'ojo{side[0]}', f'iris{side[0]}')
    def lidrot(m, ang):
        d = np.zeros((NV, 3)); d[m] = rot(BASE[m], e, (1, 0, 0), ang) - BASE[m]; return d
    key(f'eyeBlink{side}', lidrot(lid, math.radians(78)) + lidrot(lidl, math.radians(-8)))
    key(f'eyeWide{side}', lidrot(lid, math.radians(-22)) + brow_all[:, None] * np.array([0, 0, 0.003]))
    key(f'eyeSquint{side}', lidrot(lidl, math.radians(-22)) + lidrot(lid, math.radians(14)) + cheek[:, None] * np.array([0, 0, 0.002]))
    def look(axis, ang):
        d = np.zeros((NV, 3)); d[ball] = rot(BASE[ball], e, axis, ang) - BASE[ball]; return d
    # In = hacia la nariz. Para el ojo izquierdo (+x) la nariz está a -x.
    key(f'eyeLookIn{side}', look((0, 0, 1), math.radians(-26 * sx)))
    key(f'eyeLookOut{side}', look((0, 0, 1), math.radians(26 * sx)))
    key(f'eyeLookUp{side}', look((1, 0, 0), math.radians(-20)) + lidrot(lid, math.radians(-10)))
    key(f'eyeLookDown{side}', look((1, 0, 0), math.radians(22)) + lidrot(lid, math.radians(30)))
key('browInnerUp', KEYS.pop('_browInner'))
key('mouthPucker', lips[:, None] * np.stack([-x * 0.35, np.full(NV, -0.008), np.zeros(NV)], 1) + (upper - lower)[:, None] * np.array([0, 0, -0.001]))
key('mouthFunnel', lips[:, None] * np.stack([-x * 0.25, np.full(NV, -0.007), np.zeros(NV)], 1) + upper[:, None] * np.array([0, 0, 0.004]) + lower[:, None] * np.array([0, 0, -0.004]))
key('mouthLeft', lips[:, None] * np.array([0.008, 0.001, 0]))
key('mouthRight', lips[:, None] * np.array([-0.008, 0.001, 0]))
key('mouthRollLower', lower[:, None] * np.array([0, 0.004, 0.002]))
key('mouthRollUpper', upper[:, None] * np.array([0, 0.004, -0.002]))
key('mouthShrugLower', lower[:, None] * np.array([0, -0.002, 0.003]) + (SK * g(x / 0.02, (z + 0.07) / 0.015))[:, None] * np.array([0, -0.002, 0.003]))
key('mouthShrugUpper', upper[:, None] * np.array([0, -0.001, 0.003]))
key('mouthClose', (upper[:, None] * np.array([0, 0, -0.003])) + (lower[:, None] * np.array([0, 0, 0.003])))
puffm = SK * g((np.abs(x) - 0.042) / 0.016, (z + 0.030) / 0.020) * (y < 0)
key('cheekPuff', puffm[:, None] * np.stack([np.sign(x) * 0.008, np.full(NV, -0.003), np.zeros(NV)], 1))

# ---------------- Blender ----------------
bpy.ops.wm.read_factory_settings(use_empty=True)
me = bpy.data.meshes.new('Cabeza')
me.from_pydata(BASE.tolist(), [], allf)
me.update()
ob = bpy.data.objects.new('Cabeza', me); bpy.context.scene.collection.objects.link(ob)
for nm, col in (('Piel', (0.62, 0.62, 0.64, 1)), ('Ojo', (0.9, 0.9, 0.9, 1)), ('Oscuro', (0.05, 0.05, 0.06, 1))):
    m = bpy.data.materials.new(nm); m.diffuse_color = col; me.materials.append(m)
me.polygons.foreach_set('material_index', mat_of)
me.polygons.foreach_set('use_smooth', [True] * len(allf))
ob.shape_key_add(name='Basis')
for n in sorted(KEYS):
    k = ob.shape_key_add(name=n, from_mix=False); k.slider_min, k.slider_max = 0, 1; k.value = 0
    k.data.foreach_set('co', (BASE + KEYS[n]).ravel().astype(np.float32))
bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(f'{OUT}/cabeza.blend'))

# ---------------- malla compacta para la app ----------------
tris, tmat = [], []
for q, m in zip(allf, mat_of):
    if len(q) == 4:
        a, b, c, d = q
        if len({a, b, c, d}) < 4:
            u = list(dict.fromkeys(q))
            if len(u) == 3: tris.append(u); tmat.append(m)
            continue
        tris += [(a, b, c), (a, c, d)]; tmat += [m, m]
    else:
        tris.append(q); tmat.append(m)
order = np.argsort(tmat, kind='stable'); tris = np.array(tris)[order]; tmat = np.array(tmat)[order]
groups = [[int(np.searchsorted(tmat, m)), int((tmat == m).sum() * 3), int(m)] for m in range(3)]
for gr in groups: gr[0] *= 3
SC = 32767 / 0.4
def b64(a): return base64.b64encode(np.ascontiguousarray(a).tobytes()).decode()
morph = {}
for n in sorted(KEYS):
    d = KEYS[n]; nz = np.where(np.abs(d).max(1) > 2e-5)[0].astype(np.uint16)
    morph[n] = {'i': b64(nz), 'd': b64(np.round(d[nz] * SC * 4).clip(-32767, 32767).astype(np.int16))}
data = {'escala': 1 / SC, 'escala_d': 1 / (SC * 4), 'n': NV,
        'pos': b64(np.round(BASE * SC).astype(np.int16)), 'idx': b64(tris.astype(np.uint16).ravel()),
        'grupos': groups, 'morph': morph}
json.dump(data, open(f'{OUT}/cabeza.json', 'w'), separators=(',', ':'))
print('LISTO', NV, 'vértices', len(tris), 'triángulos', len(KEYS), 'expresiones', os.path.getsize(f'{OUT}/cabeza.json') // 1024, 'KB')
