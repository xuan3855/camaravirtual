"""Toma de la cámara virtual -> maqueta gris en Blender.

Uso:
  python3 construir.py escena.json recorrido.json salida [fps] [ancho]

escena.json    : escena de la app (objetos, luces, personas)
recorrido.json : "Recorrido camara.json" que baja la app
salida         : prefijo; genera salida.blend y salida.mp4
"""
import sys, os, json, math, shutil, subprocess
import bpy
from mathutils import Quaternion, Vector

esc_p, rec_p, out = sys.argv[1], sys.argv[2], sys.argv[3]
FPS = int(sys.argv[4]) if len(sys.argv) > 4 else 24
W = int(sys.argv[5]) if len(sys.argv) > 5 else 540
H = round(W * 16 / 9 / 2) * 2
esc = json.load(open(esc_p))
rec = json.load(open(rec_p))
cuadros = rec['cuadros']
DUR = cuadros[-1]['t']
N = max(1, round(DUR * FPS))

bpy.ops.wm.read_factory_settings(use_empty=True)
S = bpy.context.scene
S.render.fps = FPS
S.frame_start, S.frame_end = 1, N
S.render.resolution_x, S.render.resolution_y = W, H
S.render.engine = 'BLENDER_WORKBENCH'
sh = S.display.shading
sh.light, sh.studio_light, sh.color_type = 'STUDIO', 'Default', 'OBJECT'
sh.show_shadows, sh.shadow_intensity = True, 0.55
sh.show_cavity, sh.cavity_type = True, 'WORLD'
S.display.shadow_focus = 0.2
w = bpy.data.worlds.new('W'); S.world = w
w.color = [(lambda c: c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4)(int(esc.get('cielo', '#10131a')[i:i + 2], 16) / 255) for i in (1, 3, 5)]
S.render.film_transparent = False

def hexcol(h, a=1.0):
    return (*(int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)), a)

def add(obj, col, coll=None):
    obj.color = hexcol(col)
    return obj

# ---------- objetos ----------
for o in esc['objetos']:
    c = o['c']
    if o['t'] == 'caja':
        bpy.ops.mesh.primitive_cube_add(size=1, location=c)
        ob = bpy.context.object; ob.scale = o['s']
    elif o['t'] == 'cil':
        bpy.ops.mesh.primitive_cylinder_add(radius=o['r'], depth=o['h'], location=c, vertices=24)
        ob = bpy.context.object
        if o.get('eje') == 'x': ob.rotation_euler = (0, math.pi / 2, 0)
        if o.get('eje') == 'y': ob.rotation_euler = (math.pi / 2, 0, 0)
    elif o['t'] == 'cono':
        bpy.ops.mesh.primitive_cone_add(radius1=o['r'], depth=o['h'], location=c, vertices=o.get('lados', 7))
        ob = bpy.context.object
    else:
        bpy.ops.mesh.primitive_uv_sphere_add(radius=o['r'], location=c, segments=24, ring_count=12)
        ob = bpy.context.object
    add(ob, o['col'])
    ob.name = ('luz_' if o.get('luz') else '') + o['t']

for i, l in enumerate(esc.get('luces', [])):
    ld = bpy.data.lights.new(f'luz{i}', 'POINT'); ld.energy = l['i'] * 40; ld.color = hexcol(l['col'])[:3]
    lo = bpy.data.objects.new(f'luz{i}', ld); lo.location = l['c']; S.collection.objects.link(lo)

# ---------- personas (mismo paso que la app) ----------
def persona(pr):
    root = bpy.data.objects.new('persona', None); S.collection.objects.link(root)
    def part(kind, size, z, col, parent):
        if kind == 'cil':
            bpy.ops.mesh.primitive_cylinder_add(radius=size[0], depth=size[1], vertices=16)
        else:
            bpy.ops.mesh.primitive_uv_sphere_add(radius=size[0], segments=16, ring_count=10)
        ob = bpy.context.object; ob.parent = parent; ob.location = (0, 0, z); add(ob, col); return ob
    part('cil', (0.2, 0.6), 1.25, pr['col'], root)
    part('esf', (0.13,), 1.72, '#c7a894', root)
    def limb(x, z, ln, r, col):
        piv = bpy.data.objects.new('piv', None); S.collection.objects.link(piv); piv.parent = root; piv.location = (x, 0, z)
        part('cil', (r, ln), -ln / 2, col, piv); return piv
    legs = [limb(-0.1, 0.95, 0.92, 0.08, '#33333d'), limb(0.1, 0.95, 0.92, 0.08, '#33333d')]
    arms = [limb(-0.27, 1.5, 0.62, 0.06, pr['col']), limb(0.27, 1.5, 0.62, 0.06, pr['col'])]
    if pr.get('patineta'):
        bpy.ops.mesh.primitive_cube_add(size=1); s = bpy.context.object; s.parent = root; s.location = (0, 0, 0.06); s.scale = (0.22, 0.8, 0.04); add(s, '#c9a227')
    return root, legs, arms

def lerp_ang(a, b, k):
    return a + math.atan2(math.sin(b - a), math.cos(b - a)) * k

APP_FPS = 24
for pr in esc.get('personas', []):
    root, legs, arms = persona(pr)
    r = pr['ruta']; n = len(r) - 1
    for f in range(1, N + 1):
        t = min((f - 1) / FPS, esc.get('duracion', DUR))
        dx, dy, walking = 0, 1, False
        if t <= r[0]['t'] or not n:
            x, y = r[0]['p']
            if n: dx, dy = r[1]['p'][0] - x, r[1]['p'][1] - y
        elif t >= r[n]['t']:
            x, y = r[n]['p']; dx, dy = x - r[n - 1]['p'][0], y - r[n - 1]['p'][1]
        else:
            i = 0
            while r[i + 1]['t'] < t: i += 1
            a, b = r[i], r[i + 1]; k = (t - a['t']) / (b['t'] - a['t'])
            x = a['p'][0] + (b['p'][0] - a['p'][0]) * k; y = a['p'][1] + (b['p'][1] - a['p'][1]) * k
            dx, dy = b['p'][0] - a['p'][0], b['p'][1] - a['p'][1]; walking = bool(dx or dy) and not pr.get('patineta')
        yaw = math.atan2(dx, -dy)
        if pr.get('mira') and (not n or t >= r[n]['t']):
            ym = math.atan2(pr['mira'][0] - x, -(pr['mira'][1] - y))
            yaw = lerp_ang(yaw, ym, min(1, t - r[n]['t'])) if n else ym
        ph = t * APP_FPS * 2 * math.pi / 26; sw = math.sin(ph) * 0.45 if walking else 0
        # en la app la figura mira a -z de three (= +y de Blender) con yaw 0, y yaw gira alrededor de y arriba
        root.location = (x, y, abs(math.cos(ph)) * 0.03 if walking else 0)
        root.rotation_euler = (0, 0, yaw)
        root.keyframe_insert('location', frame=f); root.keyframe_insert('rotation_euler', frame=f)
        for piv, s in ((legs[0], sw), (legs[1], -sw), (arms[0], -sw * 0.8), (arms[1], sw * 0.8)):
            piv.rotation_euler = (s, 0, 0); piv.keyframe_insert('rotation_euler', frame=f)

# ---------- cámara desde el recorrido ----------
cd = bpy.data.cameras.new('Toma'); cd.sensor_fit = 'VERTICAL'; cd.sensor_height = 36; cd.clip_start = 0.05; cd.clip_end = 600
cam = bpy.data.objects.new('Toma', cd); S.collection.objects.link(cam); S.camera = cam
cam.rotation_mode = 'QUATERNION'
RX = Quaternion((1, 0, 0), math.radians(90))     # three (y arriba) -> Blender (z arriba)
ts = [c['t'] for c in cuadros]

def sample(t):
    import bisect
    j = bisect.bisect_right(ts, t)
    if j <= 0: a = b = cuadros[0]; k = 0
    elif j >= len(cuadros): a = b = cuadros[-1]; k = 0
    else:
        a, b = cuadros[j - 1], cuadros[j]; k = (t - a['t']) / ((b['t'] - a['t']) or 1)
    p = Vector(a['p']).lerp(Vector(b['p']), k)
    qa = Quaternion((a['q'][3], *a['q'][:3])); qb = Quaternion((b['q'][3], *b['q'][:3]))
    q = qa.slerp(qb, k)
    mm = a['mm'] * (b['mm'] / a['mm']) ** k
    return p, RX @ q, mm

prev = None
for f in range(1, N + 1):
    p, q, mm = sample((f - 1) / FPS)
    if prev is not None and prev.dot(q) < 0: q.negate()
    prev = q
    cam.location = p; cam.rotation_quaternion = q; cd.lens = mm
    cam.keyframe_insert('location', frame=f); cam.keyframe_insert('rotation_quaternion', frame=f)
    cd.keyframe_insert('lens', frame=f)

bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(out + '.blend'))

if os.environ.get('SOLO_BLEND'): sys.exit(0)
fr = out + '_cuadros'
shutil.rmtree(fr, ignore_errors=True); os.makedirs(fr)
S.render.image_settings.file_format = 'JPEG'; S.render.image_settings.quality = 92
for f in range(1, N + 1):
    S.frame_set(f); S.render.filepath = os.path.abspath(f'{fr}/{f:05d}.jpg')
    bpy.ops.render.render(write_still=True)
subprocess.run(['ffmpeg', '-v', 'error', '-y', '-framerate', str(FPS), '-i', f'{fr}/%05d.jpg',
                '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '18', '-movflags', '+faststart', out + '.mp4'], check=True)
shutil.rmtree(fr)
print('LISTO', out + '.mp4', N, 'cuadros')
