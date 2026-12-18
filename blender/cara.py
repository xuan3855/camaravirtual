"""Gestos de la app (Gestos cara.json) -> cabeza gris animada en Blender.
Uso: python3 cara.py cabeza.blend "Gestos cara.json" salida [fps] [ancho] [plano: cerca|medio|hombros]
Genera salida.blend y salida.mp4
"""
import sys, os, json, math, bisect, shutil, subprocess
import bpy
from mathutils import Quaternion
blend, gp, out = sys.argv[1], sys.argv[2], sys.argv[3]
FPS = int(sys.argv[4]) if len(sys.argv) > 4 else 24
W = int(sys.argv[5]) if len(sys.argv) > 5 else 540
PL = sys.argv[6] if len(sys.argv) > 6 else None
H = round(W * 16 / 9 / 2) * 2
G = json.load(open(gp)); C = G['cuadros']; names = G['nombres']
PL = PL or G.get('encuadre', 'cerca')
bpy.ops.wm.open_mainfile(filepath=os.path.abspath(blend))
S = bpy.context.scene; ob = bpy.data.objects['Cabeza']
# pivote en el cuello, como en la app
piv = bpy.data.objects.new('Cuello', None); S.collection.objects.link(piv); piv.location = (0, -0.01, -0.085)
ob.parent = piv; ob.location = (0, 0.01, 0.085); piv.rotation_mode = 'QUATERNION'
kb = ob.data.shape_keys.key_blocks
DUR = C[-1]['t']; N = max(1, round(DUR * FPS))
S.frame_start, S.frame_end, S.render.fps = 1, N, FPS
ts = [c['t'] for c in C]
RX = Quaternion((1, 0, 0), math.radians(90))
prev = None
for f in range(1, N + 1):
    t = (f - 1) / FPS; j = min(max(bisect.bisect_right(ts, t), 1), len(C) - 1)
    a, b = C[j - 1], C[j]; k = min(1, max(0, (t - a['t']) / ((b['t'] - a['t']) or 1)))
    for i, n in enumerate(names):
        if n in kb:
            kb[n].value = a['v'][i] + (b['v'][i] - a['v'][i]) * k; kb[n].keyframe_insert('value', frame=f)
    qa = Quaternion((a['q'][3], *a['q'][:3])); qb = Quaternion((b['q'][3], *b['q'][:3]))
    q = RX @ qa.slerp(qb, k) @ RX.inverted()          # giro de three (y arriba) a Blender (z arriba)
    if prev is not None and prev.dot(q) < 0: q.negate()
    prev = q; piv.rotation_quaternion = q; piv.keyframe_insert('rotation_quaternion', frame=f)
ENC = {'cerca': (0.0, 1.25, 18), 'medio': (-0.05, 1.6, 22), 'hombros': (-0.11, 2.1, 24)}
zc, d, fov = ENC.get(PL, ENC['cerca'])
cd = bpy.data.cameras.new('Toma'); cd.sensor_fit = 'VERTICAL'; cd.sensor_height = 36; cd.lens = 18 / math.tan(math.radians(fov / 2))
cam = bpy.data.objects.new('Toma', cd); S.collection.objects.link(cam); S.camera = cam
cam.location = (0, -d, zc + 0.02); cam.rotation_euler = (math.atan2(d, -0.02) , 0, 0)
S.render.engine = 'BLENDER_WORKBENCH'; sh = S.display.shading; sh.light = 'STUDIO'; sh.color_type = 'MATERIAL'
sh.show_cavity = True; sh.cavity_type = 'BOTH'; sh.show_shadows = True; sh.shadow_intensity = 0.25; S.display.shadow_focus = 0.6
w = bpy.data.worlds.new('W'); w.color = (0.024, 0.027, 0.033); S.world = w
S.render.resolution_x, S.render.resolution_y = W, H
bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(out + '.blend'))
if os.environ.get('SOLO_BLEND'): sys.exit(0)
fr = out + '_cuadros'; shutil.rmtree(fr, ignore_errors=True); os.makedirs(fr)
S.render.image_settings.file_format = 'JPEG'
for f in range(1, N + 1):
    S.frame_set(f); S.render.filepath = os.path.abspath(f'{fr}/{f:05d}.jpg'); bpy.ops.render.render(write_still=True)
subprocess.run(['ffmpeg', '-v', 'error', '-y', '-framerate', str(FPS), '-i', f'{fr}/%05d.jpg', '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '18', '-movflags', '+faststart', out + '.mp4'], check=True)
shutil.rmtree(fr); print('LISTO', out + '.mp4', N, 'cuadros')
