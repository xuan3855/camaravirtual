import bpy, sys, math
bpy.ops.wm.open_mainfile(filepath=sys.argv[1])
S=bpy.context.scene; ob=bpy.data.objects['Cabeza']
S.render.engine='BLENDER_WORKBENCH'; sh=S.display.shading; sh.light='STUDIO'; sh.color_type='MATERIAL'; sh.show_cavity=True; sh.cavity_type='BOTH'; sh.show_shadows=True; S.display.shadow_focus=0.6; sh.shadow_intensity=0.25
S.render.resolution_x, S.render.resolution_y = 300, 400
cd=bpy.data.cameras.new('c'); cd.lens=85; cam=bpy.data.objects.new('c',cd); S.collection.objects.link(cam); S.camera=cam
ang=float(sys.argv[3]) if len(sys.argv)>3 else 0
d=0.85; cam.location=(d*math.sin(math.radians(ang)), -d*math.cos(math.radians(ang)), 0.0); cam.rotation_euler=(math.radians(90),0,math.radians(ang))
w=bpy.data.worlds.new('w'); w.color=(0.25,0.25,0.26); S.world=w
sets=[s.split('=') for s in sys.argv[2].split(';')]
kb=ob.data.shape_keys.key_blocks
for i,s in enumerate(sys.argv[2].split('|')):
    for k in kb: k.value=0
    for kv in filter(None,s.split(',')):
        n,v=kv.split(':'); kb[n].value=float(v)
    S.render.filepath=f'/tmp/v{i}.png'; bpy.ops.render.render(write_still=True)
