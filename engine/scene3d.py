"""3D cartoon look (Blender): low-poly desert world, faceless characters with ghutra/shmagh, animals, sunset light.
Prototype: builds one scene and renders a still, to check look and speed."""
import math, random, sys
import bpy, bmesh
from mathutils import Vector

C = bpy.context
TAU = math.tau


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def mat(name, rgb, rough=0.85, emit=0.0):
    m = bpy.data.materials.get(name)
    if m: return m
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = (*rgb, 1); b.inputs['Roughness'].default_value = rough
    if emit:
        b.inputs['Emission Color'].default_value = (*rgb, 1); b.inputs['Emission Strength'].default_value = emit
    return m


def checker_mat(name, a, b, scale=14):
    m = bpy.data.materials.get(name)
    if m: return m
    m = bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree
    ch = nt.nodes.new('ShaderNodeTexChecker'); ch.inputs['Scale'].default_value = scale
    ch.inputs['Color1'].default_value = (*a, 1); ch.inputs['Color2'].default_value = (*b, 1)
    nt.links.new(ch.outputs['Color'], nt.nodes['Principled BSDF'].inputs['Base Color'])
    nt.nodes['Principled BSDF'].inputs['Roughness'].default_value = 0.9
    return m


def noise_mat(name, a, b, scale=8.0, rough=0.8, detail=6.0):
    m = bpy.data.materials.get(name)
    if m: return m
    m = bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree
    nz = nt.nodes.new('ShaderNodeTexNoise'); nz.inputs['Scale'].default_value = scale; nz.inputs['Detail'].default_value = detail
    rp = nt.nodes.new('ShaderNodeValToRGB'); rp.color_ramp.elements[0].color = (*a, 1); rp.color_ramp.elements[1].color = (*b, 1)
    nt.links.new(nz.outputs['Fac'], rp.inputs['Fac']); nt.links.new(rp.outputs['Color'], nt.nodes['Principled BSDF'].inputs['Base Color'])
    nt.nodes['Principled BSDF'].inputs['Roughness'].default_value = rough
    return m


def brick_mat(name, a, b, mortar, scale=4.0):
    m = bpy.data.materials.get(name)
    if m: return m
    m = bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree
    br = nt.nodes.new('ShaderNodeTexBrick'); br.inputs['Scale'].default_value = scale
    br.inputs['Color1'].default_value = (*a, 1); br.inputs['Color2'].default_value = (*b, 1); br.inputs['Mortar'].default_value = (*mortar, 1)
    tc = nt.nodes.new('ShaderNodeTexCoord'); nt.links.new(tc.outputs['Object'], br.inputs['Vector'])
    nt.links.new(br.outputs['Color'], nt.nodes['Principled BSDF'].inputs['Base Color'])
    nt.nodes['Principled BSDF'].inputs['Roughness'].default_value = 0.85
    return m


def glass_mat(name, rgb, emit=0.0):
    m = bpy.data.materials.get(name)
    if m: return m
    m = mat(name, rgb, rough=0.08, emit=emit)
    m.node_tree.nodes['Principled BSDF'].inputs['Metallic'].default_value = 0.6
    return m


def phys_sky(kind='sunset', sun_dir_deg=200):
    """Physically based sky (Blender sky model); returns sun elevation in degrees."""
    world = bpy.data.worlds.new('w'); C.scene.world = world; world.use_nodes = True; nt = world.node_tree
    bg = nt.nodes['Background']
    if kind == 'night':
        bg.inputs['Color'].default_value = (0.008, 0.012, 0.035, 1); bg.inputs['Strength'].default_value = 1.0
        return -10
    sk = nt.nodes.new('ShaderNodeTexSky'); sk.sky_type = 'MULTIPLE_SCATTERING'
    elev = {'sunset': 3.5, 'day': 38, 'morning': 14}.get(kind, 3.5)
    sk.sun_elevation = math.radians(elev); sk.sun_rotation = math.radians(sun_dir_deg); sk.sun_disc = True
    try: sk.sun_size = math.radians(2.2)
    except Exception: pass
    sk.altitude = 50; sk.air_density = 1.0; sk.aerosol_density = 2.2 if kind == 'sunset' else 1.0
    nt.links.new(sk.outputs['Color'], bg.inputs['Color']); bg.inputs['Strength'].default_value = 0.22 if kind == 'sunset' else 0.12
    return elev


def hex2(h):
    h = h.lstrip('#'); return tuple((int(h[i:i + 2], 16) / 255) ** 2.2 for i in (0, 2, 4))


INK = None


def outline(ob, w=0.035):
    """Cartoon ink line: inverted hull (off: Freestyle draws the lines)."""
    global INK
    return
    if INK is None:
        INK = bpy.data.materials.new('ink'); INK.use_nodes = True; nt = INK.node_tree
        nt.nodes.remove(nt.nodes['Principled BSDF'])
        geo = nt.nodes.new('ShaderNodeNewGeometry'); mix = nt.nodes.new('ShaderNodeMixShader')
        tr = nt.nodes.new('ShaderNodeBsdfTransparent'); em = nt.nodes.new('ShaderNodeEmission')
        em.inputs['Color'].default_value = (0.03, 0.025, 0.02, 1)
        lp = nt.nodes.new('ShaderNodeLightPath'); inv = nt.nodes.new('ShaderNodeMath'); inv.operation = 'SUBTRACT'; inv.inputs[0].default_value = 1
        mx = nt.nodes.new('ShaderNodeMath'); mx.operation = 'MAXIMUM'
        nt.links.new(lp.outputs['Is Camera Ray'], inv.inputs[1])
        nt.links.new(geo.outputs['Backfacing'], mx.inputs[0]); nt.links.new(inv.outputs[0], mx.inputs[1])
        nt.links.new(mx.outputs[0], mix.inputs['Fac'])   # ink only for the camera, never blocks light
        nt.links.new(em.outputs[0], mix.inputs[1]); nt.links.new(tr.outputs[0], mix.inputs[2])
        nt.links.new(mix.outputs[0], nt.nodes['Material Output'].inputs['Surface'])
        INK.use_backface_culling = False
        try: INK.surface_render_method = 'BLENDED'
        except Exception: pass
    ob.data.materials.append(INK)
    mod = ob.modifiers.new('ink', 'SOLIDIFY'); mod.thickness = w; mod.offset = 1
    mod.use_flip_normals = True; mod.material_offset = len(ob.data.materials) - 1


def add(kind, loc=(0, 0, 0), scale=(1, 1, 1), rot=(0, 0, 0), m=None, parent=None, ink=0.03, smooth=False, **kw):
    getattr(bpy.ops.mesh, 'primitive_' + kind + '_add')(location=loc, rotation=rot, **kw)
    ob = C.active_object; ob.scale = scale
    if m: ob.data.materials.append(m)
    if smooth: bpy.ops.object.shade_smooth()
    if parent: ob.parent = parent
    if ink: outline(ob, ink)
    return ob


def empty(name, loc=(0, 0, 0), parent=None):
    e = bpy.data.objects.new(name, None); C.collection.objects.link(e); e.location = (tuple(loc) + (0,))[:3]
    if parent: e.parent = parent
    return e


# ------------------------------------------------------------------ characters
def man(name, loc, facing=0.0, head='ghutra', thobe='#EEE9DF', skin=None):
    root = empty(name, loc); root.rotation_euler[2] = facing
    white = mat('thobe_' + thobe, hex2(thobe))
    body = add('cylinder', (0, 0, 0.62), (0.26, 0.2, 0.62), m=white, parent=root, vertices=12)
    # taper the thobe a bit wider at the bottom
    me = body.data
    for v in me.vertices:
        if v.co.z < 0: v.co.x *= 1.12; v.co.y *= 1.12
    sk = mat('face', hex2('#F4EFE6'))
    headob = add('uv_sphere', (0, -0.06, 1.5), (0.25, 0.23, 0.3), m=sk, parent=root, segments=16, ring_count=10, smooth=True)
    if head in ('ghutra', 'shmagh'):
        cloth = mat('ghutra', hex2('#F7F4EE')) if head == 'ghutra' else checker_mat('shmagh', hex2('#C8232C'), hex2('#F5F1EA'))
        g = add('cylinder', (0, 0.03, 1.45), (0.33, 0.31, 0.42), m=cloth, parent=root, vertices=16, smooth=True)
        for v in g.data.vertices:   # flare to the shoulders, open at the face
            if v.co.z < 0: v.co.x *= 1.25; v.co.y *= 1.15
            if v.co.y < -0.5: v.co.y = -0.45 if v.co.z > 0 else -0.2
        add('uv_sphere', (0, 0.03, 1.86), (0.33, 0.31, 0.12), m=cloth, parent=root, segments=16, ring_count=8, smooth=True)
        agal = add('torus', (0, 0.03, 1.9), (0.31, 0.29, 0.6), m=mat('agal', hex2('#151515')), parent=root,
                   major_radius=1, minor_radius=0.09, ink=0)
    feet = mat('sandal', hex2('#2a2320'))
    for sx in (-0.1, 0.1):
        add('cube', (sx, -0.04, 0.03), (0.07, 0.11, 0.03), m=feet, parent=root, ink=0.015)
    return root


def camel(name, loc, facing=0.0, color='#B7743C'):
    root = empty(name, loc); root.rotation_euler[2] = facing
    fur = mat('camel_' + color, hex2(color)); dark = mat('hoof', hex2('#5a3b22'))
    add('cube', (0, 0, 1.45), (0.75, 0.32, 0.32), m=fur, parent=root)
    add('uv_sphere', (0.05, 0, 1.85), (0.38, 0.28, 0.3), m=fur, parent=root, segments=10, ring_count=6)   # hump
    neck = add('cube', (0.9, 0, 1.85), (0.14, 0.13, 0.5), rot=(0, -0.55, 0), m=fur, parent=root)
    add('cube', (1.18, 0, 2.28), (0.26, 0.14, 0.13), m=fur, parent=root)   # head
    for x in (-0.55, 0.55):
        for y in (-0.2, 0.2):
            add('cube', (x, y, 0.62), (0.08, 0.08, 0.62), m=fur, parent=root)
            add('cube', (x, y, 0.04), (0.1, 0.1, 0.05), m=dark, parent=root, ink=0.015)
    add('cube', (-0.8, 0, 1.3), (0.04, 0.04, 0.3), rot=(0, 0.3, 0), m=fur, parent=root, ink=0.015)   # tail
    return root


def sheep(name, loc, facing=0.0):
    root = empty(name, loc); root.rotation_euler[2] = facing
    wool = mat('wool', hex2('#F1EEE6')); dark = mat('sheepface', hex2('#3b3533'))
    add('uv_sphere', (0, 0, 0.55), (0.45, 0.3, 0.3), m=wool, parent=root, segments=10, ring_count=6)
    add('cube', (0.45, 0, 0.7), (0.13, 0.11, 0.13), m=dark, parent=root)
    for x in (-0.25, 0.25):
        for y in (-0.13, 0.13):
            add('cube', (x, y, 0.2), (0.04, 0.04, 0.2), m=dark, parent=root, ink=0.012)
    return root


def palm(loc, h=4.0):
    root = empty('palm', loc)
    trunk = mat('trunk', hex2('#7a5a3a')); leaf = mat('leaf', hex2('#5b8a3a'))
    add('cylinder', (0, 0, h / 2), (0.14, 0.14, h / 2), m=trunk, parent=root, vertices=7, ink=0.02)
    for k in range(7):
        a = k / 7 * TAU
        add('cube', (math.cos(a) * 0.8, math.sin(a) * 0.8, h - 0.15), (0.85, 0.16, 0.03), rot=(0, 0.35, a), m=leaf, parent=root, ink=0.015)
    return root


def acacia(loc):
    root = empty('acacia', loc)
    add('cylinder', (0, 0, 1.2), (0.12, 0.12, 1.2), m=mat('trunk', hex2('#7a5a3a')), parent=root, vertices=6, ink=0.02)
    add('cylinder', (0, 0, 2.5), (1.6, 1.6, 0.22), m=mat('acacia_leaf', hex2('#6f8f3c')), parent=root, vertices=9, ink=0.02)
    return root


def rock(loc, s=0.5):
    r = add('ico_sphere', loc, (s, s * 0.8, s * 0.6), m=mat('rock', hex2('#a8a196')), subdivisions=1, ink=0.02)
    return r


def tent(loc, facing=0.0):
    root = empty('tent', loc); root.rotation_euler[2] = facing
    add('cone', (0, 0, 1.0), (2.2, 1.4, 1.0), m=mat('tent', hex2('#3a2b25')), parent=root, vertices=4, ink=0.03)
    return root


# ------------------------------------------------------------------ world
def desert(sky='sunset', seed=3):
    random.seed(seed)
    ground = add('plane', (0, 0, 0), (60, 60, 1), m=mat('sand', hex2('#D9B47E')), ink=0)
    # dunes in the distance
    for k in range(9):
        x = random.uniform(-40, 40); y = random.uniform(22, 40)
        add('uv_sphere', (x, y, -2), (random.uniform(8, 14), random.uniform(5, 8), random.uniform(3.5, 5.5)),
            m=mat('dune', hex2('#D29E66')), segments=12, ring_count=8, smooth=True, ink=0)
    grass = mat('grass', hex2('#B9A24E'))
    for k in range(60):
        x = random.uniform(-9, 9); y = random.uniform(-2, 14)
        add('cone', (x, y, 0.14), (0.04, 0.04, 0.14), m=grass, vertices=3, ink=0)
    world = bpy.data.worlds.new('w'); C.scene.world = world; world.use_nodes = True; nt = world.node_tree
    bg = nt.nodes['Background']
    tc = nt.nodes.new('ShaderNodeTexCoord'); sep = nt.nodes.new('ShaderNodeSeparateXYZ'); ramp = nt.nodes.new('ShaderNodeValToRGB')
    nt.links.new(tc.outputs['Generated'], sep.inputs[0]); nt.links.new(sep.outputs['Z'], ramp.inputs['Fac'])
    cols = {'sunset': ['#F3A35C', '#E98A8A', '#B77FB0'], 'day': ['#F2E6CF', '#BBD6EA', '#7FB2DE'], 'night': ['#2b2d55', '#1b1d3a', '#0d0f22']}[sky]
    ramp.color_ramp.elements[0].position = 0.0; ramp.color_ramp.elements[0].color = (*hex2(cols[0]), 1)
    ramp.color_ramp.elements[1].position = 0.55; ramp.color_ramp.elements[1].color = (*hex2(cols[2]), 1)
    e = ramp.color_ramp.elements.new(0.18); e.color = (*hex2(cols[1]), 1)
    nt.links.new(ramp.outputs['Color'], bg.inputs['Color']); bg.inputs['Strength'].default_value = 1.0
    if sky == 'sunset':   # a big glowing sun low on the horizon
        add('uv_sphere', (-18, 70, 7), (4.5, 4.5, 4.5), m=mat('sundisk', (1.0, 0.55, 0.18), emit=2.2), ink=0, segments=24, ring_count=12, smooth=True)
    sun_col = {'sunset': (1.0, 0.78, 0.6), 'day': (1, 0.97, 0.92), 'night': (0.5, 0.55, 0.9)}[sky]
    # key light: low golden sun from behind-left -> long shadows and glowing rims
    bpy.ops.object.light_add(type='SUN', rotation=(math.radians(78 if sky == 'sunset' else 45), 0, math.radians(200)))
    sun = C.active_object; sun.data.energy = 5.0 if sky != 'night' else 0.8; sun.data.color = sun_col; sun.data.angle = math.radians(3)
    # soft cool fill from the camera side so faces are not black
    bpy.ops.object.light_add(type='SUN', rotation=(math.radians(55), 0, math.radians(20)))
    fill = C.active_object; fill.data.energy = 1.2; fill.data.color = (0.75, 0.8, 1.0); fill.data.use_shadow = False
    bg.inputs['Strength'].default_value = 0.8
    return ground


def camera(loc, target, lens=35):
    bpy.ops.object.camera_add(location=loc); cam = C.active_object; cam.data.lens = lens
    d = Vector(target) - Vector(loc); cam.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
    C.scene.camera = cam
    return cam


def glow(sc):
    """Bloom around bright light, warm haze toward the horizon."""
    try:
        sc.use_nodes = True
        nt = sc.node_tree if hasattr(sc, 'node_tree') and sc.node_tree else None
        if nt is None:
            nt = bpy.data.node_groups.new('comp', 'CompositorNodeTree'); sc.compositing_node_group = nt
            rl = nt.nodes.new('CompositorNodeRLayers'); out = nt.nodes.new('NodeGroupOutput')
            nt.interface.new_socket('Image', in_out='OUTPUT', socket_type='NodeSocketColor')
        else:
            rl = nt.nodes['Render Layers']; out = nt.nodes['Composite']
        g = nt.nodes.new('CompositorNodeGlare')
        if 'Type' in g.inputs:   # Blender 5: settings are inputs
            for k, v in (('Type', 'Bloom'), ('Quality', 'Medium'), ('Threshold', 1.5), ('Strength', 0.35), ('Size', 0.45)):
                try: g.inputs[k].default_value = v
                except Exception as e: print('glare', k, e)
        else:
            for k, v in (('glare_type', 'BLOOM'), ('quality', 'MEDIUM'), ('threshold', 1.4), ('size', 8)):
                try: setattr(g, k, v)
                except Exception: pass
        nt.links.new(rl.outputs['Image'], g.inputs[0]); nt.links.new(g.outputs[0], out.inputs[0])
    except Exception as e:
        print('glow skipped:', e)


def gold():
    """Polished gold: metallic and shiny."""
    m = bpy.data.materials.get('gold_metal')
    if m: return m
    m = mat('gold_metal', hex2('#E0B04A'), rough=0.22)
    m.node_tree.nodes['Principled BSDF'].inputs['Metallic'].default_value = 1.0
    return m


def noline(ob):
    """Keep an object out of the ink outlines (used for the light figures)."""
    col = bpy.data.collections.get('noline')
    if col is None:
        col = bpy.data.collections.new('noline'); C.scene.collection.children.link(col)
    for c in list(ob.users_collection): c.objects.unlink(ob)
    col.objects.link(ob)


def aim(cam, loc, target, lens=None):
    cam.location = loc
    cam.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
    if lens: cam.data.lens = lens


def setup_render(w=1080, h=1920, engine='EEVEE', samples=16, line=1.4):
    sc = C.scene
    sc.render.resolution_x, sc.render.resolution_y = w, h
    sc.render.resolution_percentage = 100
    try:
        sc.render.engine = 'BLENDER_EEVEE_NEXT' if engine == 'EEVEE' else 'CYCLES'
    except TypeError:
        sc.render.engine = 'BLENDER_EEVEE' if engine == 'EEVEE' else 'CYCLES'
    if sc.render.engine == 'CYCLES':
        sc.cycles.samples = samples; sc.cycles.use_denoising = True; sc.cycles.device = 'CPU'
        cy = sc.cycles   # speed: few bounces, adaptive sampling, no caustics
        for k, v in (('max_bounces', 3), ('diffuse_bounces', 2), ('glossy_bounces', 1), ('transmission_bounces', 1),
                     ('transparent_max_bounces', 4), ('volume_bounces', 0), ('caustics_reflective', False), ('caustics_refractive', False),
                     ('use_adaptive_sampling', True), ('adaptive_threshold', 0.06), ('denoising_prefilter', 'FAST'), ('blur_glossy', 1.0)):
            try: setattr(cy, k, v)
            except Exception: pass
    else:
        sc.eevee.taa_render_samples = samples
    try:
        import os
        vt = os.environ.get('VT', 'Khronos PBR Neutral'); sc.view_settings.view_transform = vt
        if vt == 'AgX': sc.view_settings.look = 'AgX - Punchy'
    except TypeError:
        sc.view_settings.view_transform = 'Standard'
    sc.view_settings.exposure = -0.2
    glow(sc)
    sc.render.use_freestyle = line > 0.05; sc.render.line_thickness_mode = 'ABSOLUTE'; sc.render.line_thickness = max(max(line, 0.1) * w / 540, 1.2 if line > 0.05 else 0.1)
    ls = C.view_layer.freestyle_settings.linesets[0] if C.view_layer.freestyle_settings.linesets else C.view_layer.freestyle_settings.linesets.new('ink')
    ls.select_by_visibility = True; ls.select_silhouette = True; ls.select_border = True; ls.select_crease = False
    col = bpy.data.collections.get('noline')
    if col is not None:
        ls.select_by_collection = True; ls.collection = col; ls.collection_negation = 'EXCLUSIVE'
    if ls.linestyle is None: ls.linestyle = bpy.data.linestyles.new('ink')
    ls.linestyle.color = (0.05, 0.04, 0.035)


if __name__ == '__main__':
    import time
    out = sys.argv[-1] if sys.argv[-1].endswith('.png') else '/tmp/s3d.png'
    engine = 'CYCLES' if '--cycles' in sys.argv else 'EEVEE'
    t = time.time()
    reset(); desert('sunset')
    man('a', (0.2, 0, 0), facing=math.radians(10))
    man('b', (-1.1, 0.6, 0), facing=math.radians(-35), head='shmagh')
    man('c', (1.4, 1.0, 0), facing=math.radians(30))
    camel('cam', (-2.5, 4.2, 0), facing=math.radians(20))
    for k, (x, y) in enumerate([(3, 6), (4.2, 7.5), (2.2, 8.2)]): sheep(f's{k}', (x, y, 0), facing=k)
    palm((-5, 9)); palm((-3.5, 12), 5); acacia((5.5, 11)); tent((7, 16), 0.4)
    for p in [(1.0, -1.2), (-1.8, -0.8), (2.6, 2.5)]: rock((*p, 0.1), 0.35)
    camera((0.9, -5.6, 1.5), (-0.6, 3, 1.7), lens=28)
    setup_render(int(__import__('os').environ.get('W', 540)), int(__import__('os').environ.get('W', 540)) * 16 // 9, engine, int(next((a[2:] for a in sys.argv if a.startswith('-s')), 16)))
    C.scene.render.filepath = out
    bpy.ops.render.render(write_still=True)
    t1 = time.time(); C.scene.frame_set(2); bpy.ops.render.render(write_still=False); print('second frame', round(time.time() - t1, 1))
    print('render', engine, round(time.time() - t, 1), 's ->', out)
