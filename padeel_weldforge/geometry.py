# SPDX-License-Identifier: GPL-3.0-or-later
"""Clean procedural weld surfaces, built without changing source objects.

The continuous styles use one connected skin.  The two discrete styles use
closed beads with a single vertex at each pole.  Reference-image styles have
their own surface generator so existing project geometry stays unchanged.
Path extraction and length trimming deliberately live outside this module.
"""

import math
import random
from bisect import bisect_right
from types import SimpleNamespace

import bpy
import bmesh
from mathutils import Quaternion, Vector


_EPS = 1.0e-10
_MAX_VERTICES = 180000
_CONTINUOUS = {"MIG", "TIG", "SEAM", "STICK", "ROPE", "ZIGZAG"}
_REFERENCE_CONTINUOUS = {"SMOOTH_BEAD", "STACKED_DIMES"}


def _clamp(value, minimum, maximum):
    return max(minimum, min(maximum, value))


def _smoothstep(value):
    value = _clamp(value, 0.0, 1.0)
    return value * value * (3.0 - 2.0 * value)


def _safe_unit(vector, fallback):
    if vector.length_squared > _EPS * _EPS:
        return vector.normalized()
    return fallback.copy()


def _path_data(path, metric_matrix=None):
    """Copy, validate and remove consecutive duplicate input samples."""
    source_points = list(path.points)
    source_normals = list(getattr(path, "normals", []) or [])
    if source_normals and len(source_normals) != len(source_points):
        raise ValueError("Jumlah normal jalur tidak sesuai dengan jumlah titik.")
    points, normals = [], []
    for index, point in enumerate(source_points):
        point = Vector(point)
        if not all(math.isfinite(component) for component in point):
            raise ValueError("Jalur las memiliki koordinat yang tidak valid.")
        if points and (point - points[-1]).length_squared < _EPS * _EPS:
            continue
        points.append(point.copy())
        if source_normals:
            normal = Vector(source_normals[index])
            if not all(math.isfinite(component) for component in normal):
                raise ValueError("Jalur las memiliki normal yang tidak valid.")
            normals.append(normal.copy())
    closed = bool(getattr(path, "closed", False))
    if closed and len(points) > 2 and (points[0] - points[-1]).length < _EPS:
        points.pop()
        if normals:
            normals.pop()
    if len(points) < (3 if closed else 2):
        raise ValueError("Jalur las membutuhkan sedikitnya dua titik berbeda.")
    distance = [0.0]
    stop = len(points) if closed else len(points) - 1
    for index in range(stop):
        delta = points[(index + 1) % len(points)] - points[index]
        if metric_matrix is not None:
            delta = metric_matrix.to_3x3() @ delta
        distance.append(distance[-1] + delta.length)
    if distance[-1] < 1.0e-8:
        raise ValueError("Jalur las terlalu pendek untuk dibuat.")
    return points, normals, closed, distance


def _sample_data(points, normals, closed, distance, fractions):
    """Resample at supplied arclength fractions; never trim the path here."""
    result, result_normals = [], []
    segment = 0
    for fraction in fractions:
        position = _clamp(fraction, 0.0, 1.0) * distance[-1]
        while segment < len(distance) - 2 and distance[segment + 1] < position:
            segment += 1
        following = (segment + 1) % len(points)
        span = distance[segment + 1] - distance[segment]
        blend = (position - distance[segment]) / span if span > _EPS else 0.0
        result.append(points[segment].lerp(points[following], blend))
        if normals:
            interpolated = normals[segment].lerp(normals[following], blend)
            result_normals.append(_safe_unit(interpolated, normals[segment]))
    return result, result_normals


def _tangents(points, closed):
    result = []
    for index, point in enumerate(points):
        previous = points[(index - 1) % len(points)] if index > 0 or closed else point
        following = points[(index + 1) % len(points)] if index < len(points) - 1 or closed else point
        backward = point - previous
        forward = following - point
        if backward.length_squared > _EPS * _EPS:
            backward.normalize()
        if forward.length_squared > _EPS * _EPS:
            forward.normalize()
        tangent = backward + forward
        if tangent.length_squared < _EPS * _EPS:
            tangent = forward if forward.length_squared > _EPS * _EPS else backward
        result.append(_safe_unit(tangent, Vector((1.0, 0.0, 0.0))))
    return result


def _project_normal(normal, tangent):
    return normal - tangent * normal.dot(tangent)


def _frames(points, supplied_normals, closed, props, tangent_hints=None):
    """Surface-aligned frames with transport fallback and closed-loop correction."""
    tangents = tangent_hints if tangent_hints is not None else _tangents(points, closed)
    mode = getattr(props, "normal_mode", "SURFACE")
    reference = {
        "X": Vector((1.0, 0.0, 0.0)),
        "Y": Vector((0.0, 1.0, 0.0)),
        "Z": Vector((0.0, 0.0, 1.0)),
    }.get(mode, Vector((0.0, 0.0, 1.0)))
    surface = mode == "SURFACE" and len(supplied_normals) == len(points)
    initial = supplied_normals[0] if surface else reference
    initial = _project_normal(initial, tangents[0])
    if initial.length_squared < 1.0e-12:
        fallback = min(
            (Vector((1, 0, 0)), Vector((0, 1, 0)), Vector((0, 0, 1))),
            key=lambda axis: abs(axis.dot(tangents[0])),
        )
        initial = _project_normal(fallback, tangents[0])
    normals = [initial.normalized()]
    for index in range(1, len(points)):
        rotation = tangents[index - 1].rotation_difference(tangents[index])
        transported = _project_normal(rotation @ normals[-1], tangents[index])
        transported = _safe_unit(transported, normals[-1])
        if surface:
            candidate = _project_normal(supplied_normals[index], tangents[index])
        elif mode != "SURFACE":
            candidate = _project_normal(reference, tangents[index])
        else:
            candidate = transported
        if candidate.length_squared < 1.0e-10:
            candidate = transported
        else:
            candidate.normalize()
            # Normal averaging at hard edges can switch sign.  Keep the frame
            # continuous; Flip Normal remains an explicit artist control.
            if candidate.dot(transported) < -0.2:
                candidate.negate()
        normals.append(candidate)

    # Parallel transport may accumulate twist on a non-planar closed curve.
    # Spread the closing correction around the loop instead of leaving a seam.
    if closed and not surface and mode == "SURFACE" and len(points) > 2:
        closing = tangents[-1].rotation_difference(tangents[0]) @ normals[-1]
        closing = _safe_unit(_project_normal(closing, tangents[0]), normals[0])
        correction = math.atan2(
            tangents[0].dot(closing.cross(normals[0])),
            _clamp(closing.dot(normals[0]), -1.0, 1.0),
        )
        for index in range(1, len(normals)):
            normals[index] = Quaternion(tangents[index], correction * index / len(normals)) @ normals[index]

    roll = float(getattr(props, "roll", 0.0))
    if getattr(props, "flip_normal", False):
        roll += math.pi
    binormals = []
    for index, tangent in enumerate(tangents):
        normal = Quaternion(tangent, roll) @ normals[index] if roll else normals[index]
        binormal = tangent.cross(normal).normalized()
        normal = binormal.cross(tangent).normalized()
        normals[index] = normal
        binormals.append(binormal)
    return tangents, normals, binormals


class _Builder:
    def __init__(self):
        self.vertices = []
        self.faces = []
        self.uvs = []
        self.heat_uvs = []
        self.smooth = []

    def vertex(self, coordinate):
        self.vertices.append(tuple(coordinate))
        return len(self.vertices) - 1

    def face(self, vertices, uvs, heat_uvs, smooth=True):
        self.faces.append(tuple(vertices))
        self.uvs.append(tuple(uvs))
        self.heat_uvs.append(tuple(heat_uvs))
        self.smooth.append(smooth)

    def mesh(self, name, smooth):
        mesh = bpy.data.meshes.new(name)
        try:
            mesh.from_pydata(self.vertices, [], self.faces)
            mesh.update(calc_edges=True)
            regular = mesh.uv_layers.new(name="UVMap")
            heat = mesh.uv_layers.new(name="PWS_Heat")
            for polygon, uvs, heat_uvs, face_smooth in zip(mesh.polygons, self.uvs, self.heat_uvs, self.smooth):
                polygon.use_smooth = bool(smooth and face_smooth)
                for loop_index, uv, heat_uv in zip(polygon.loop_indices, uvs, heat_uvs):
                    regular.data[loop_index].uv = uv
                    heat.data[loop_index].uv = heat_uv
            mesh.uv_layers.active = regular
            regular.active_render = True
            # Recalculate from the closed surface rather than relying on a
            # version-specific auto-smooth property.
            bm = bmesh.new()
            try:
                bm.from_mesh(mesh)
                bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
                bm.to_mesh(mesh)
            finally:
                bm.free()
            mesh.update()
            return mesh
        except Exception:
            bpy.data.meshes.remove(mesh)
            raise


class _Noise:
    """Seeded, smoothly interpolated variation that also wraps on loops."""
    def __init__(self, seed, count, closed):
        rng = random.Random(seed)
        self.values = [rng.uniform(-1.0, 1.0) for _ in range(max(4, int(math.ceil(count))) + 1)]
        if closed:
            self.values[-1] = self.values[0]

    def __call__(self, fraction):
        value = _clamp(fraction, 0.0, 1.0) * (len(self.values) - 1)
        index = min(len(self.values) - 2, int(value))
        blend = _smoothstep(value - index)
        return self.values[index] * (1.0 - blend) + self.values[index + 1] * blend


def _taper(fraction, props, closed):
    if closed:
        return 1.0
    start = _clamp(float(getattr(props, "taper_start", 0.04)), 0.0, 0.45)
    end = _clamp(float(getattr(props, "taper_end", 0.04)), 0.0, 0.45)
    scale = 1.0
    if start > 0.0:
        scale *= 0.18 + 0.82 * _smoothstep(fraction / start)
    if end > 0.0:
        scale *= 0.18 + 0.82 * _smoothstep((1.0 - fraction) / end)
    return scale


def _quality(props, cycles):
    quality = getattr(props, "resolution", "BALANCED")
    radial = int(_clamp(int(getattr(props, "radial_segments", 16)), 8, 48))
    if quality == "DRAFT":
        radial = min(radial, 12)
        longitudinal = max(32, cycles * 6)
    elif quality == "HIGH":
        radial = min(48, max(24, radial + radial // 2))
        longitudinal = max(128, cycles * 20)
    else:
        longitudinal = max(64, cycles * 12)
    budget = int(getattr(props, "_vertex_budget", _MAX_VERTICES))
    longitudinal = min(int(math.ceil(longitudinal)), max(16, budget // radial - 2))
    return radial, longitudinal


def _continuous(builder, data, props, style, cycles):
    source_points, source_normals, closed, distance = data
    radial, longitudinal = _quality(props, cycles)
    # Preserve bends that are more detailed than the pattern itself.
    budget = int(getattr(props, "_vertex_budget", _MAX_VERTICES))
    longitudinal = min(budget // radial - 2, max(longitudinal, len(source_points)))
    ring_count = longitudinal if closed else longitudinal + 1
    fractions = [index / longitudinal for index in range(ring_count)]
    points, hints = _sample_data(source_points, source_normals, closed, distance, fractions)
    tangents, normals, binormals = _frames(points, hints, closed, props)
    width = max(1.0e-6, float(props.width))
    height = max(1.0e-6, float(props.thickness))
    half_width = width * 0.5
    offset = float(getattr(props, "normal_offset", 0.0))
    variation = _clamp(float(getattr(props, "randomness", 0.12)), 0.0, 1.0)
    profile = _clamp(float(getattr(props, "bead_profile", 0.65)), 0.0, 1.0)
    seed = int(getattr(props, "seed", 42))
    noise_width = _Noise(seed + 17, cycles, closed)
    noise_height = _Noise(seed + 37, cycles, closed)
    noise_center = _Noise(seed + 71, cycles, closed)
    rings, centers = [], []
    for index, fraction in enumerate(fractions):
        tangent, normal, binormal = tangents[index], normals[index], binormals[index]
        n_width, n_height, n_center = noise_width(fraction), noise_height(fraction), noise_center(fraction)
        center = points[index] + normal * offset
        phase = fraction * cycles
        taper = _taper(fraction, props, closed)
        if style == "ZIGZAG":
            center += binormal * (math.sin(phase * math.tau) * half_width * 0.60)
        elif style == "STICK":
            center += binormal * (n_center * half_width * variation * 0.30)
        centers.append(center)
        ring = []
        for side in range(radial):
            angle = math.tau * side / radial
            lateral, vertical = math.cos(angle), math.sin(angle)
            top = max(0.0, vertical)
            w_scale = 1.0 + n_width * variation * 0.08
            h_scale = 1.0 + n_height * variation * 0.10
            if style in {"TIG", "MIG"}:
                # The ripple phase bends across the crown, so a top view shows
                # actual crescent-shaped scales rather than straight rings.
                bend = (0.12 + profile * 0.31) if style == "TIG" else (0.10 + profile * 0.23)
                local_phase = phase - bend * lateral * lateral
                if style == "MIG":
                    local_phase += n_center * variation * 0.10
                wave = (0.5 + 0.5 * math.cos(math.tau * local_phase))
                ridge = wave ** (2.8 if style == "TIG" else 1.7)
                amplitude = (0.19 + 0.23 * profile) if style == "TIG" else (0.17 + 0.20 * profile)
                h_scale *= 1.0 - amplitude + amplitude * ridge
                w_scale *= 0.94 + 0.06 * ridge
            elif style == "STICK":
                wave = math.cos(math.tau * phase + n_center * 0.6)
                h_scale *= 0.91 + 0.12 * wave + n_height * variation * 0.26
                w_scale *= 0.96 + n_width * variation * 0.20
            elif style == "ROPE":
                spiral = math.cos(2.0 * angle - math.tau * phase)
                h_scale *= 0.90 + (0.13 + 0.13 * profile) * spiral
                w_scale *= 0.94 + (0.10 + 0.10 * profile) * spiral
            elif style == "ZIGZAG":
                h_scale *= 0.90 + 0.10 * math.cos(phase * math.tau) ** 2
            else:
                h_scale *= 0.98 + 0.02 * math.cos(phase * math.tau)
            # A broad crown and a shallow underside make the seam sit into
            # the contact area. The skin remains a closed ellipse-like tube.
            crown = top ** 0.85 if vertical >= 0.0 else vertical * 0.24
            local_y = lateral * half_width * max(0.2, w_scale) * taper
            local_z = crown * height * max(0.2, h_scale) * taper
            ring.append(builder.vertex(center + binormal * local_y + normal * local_z))
        rings.append(ring)

    for index in range(longitudinal):
        following = (index + 1) % ring_count
        u0, u1 = index / longitudinal, (index + 1) / longitudinal
        for side in range(radial):
            sn = (side + 1) % radial
            v0, v1 = side / radial, (side + 1) / radial
            h0 = 0.5 + 0.5 * math.cos(math.tau * v0)
            h1 = 0.5 + 0.5 * math.cos(math.tau * v1)
            builder.face(
                (rings[index][side], rings[following][side], rings[following][sn], rings[index][sn]),
                ((u0, v0), (u1, v0), (u1, v1), (u0, v1)),
                ((u0, h0), (u1, h0), (u1, h1), (u0, h1)),
            )
    if not closed:
        for endpoint in (0, -1):
            cap_center = builder.vertex(centers[endpoint])
            u = 0.0 if endpoint == 0 else 1.0
            for side in range(radial):
                sn = (side + 1) % radial
                v0, v1 = side / radial, (side + 1) / radial
                a0, a1 = math.tau * v0, math.tau * v1
                vertices = (cap_center, rings[endpoint][side], rings[endpoint][sn])
                uvs = ((0.5, 0.5), (0.5 + 0.5 * math.cos(a0), 0.5 + 0.5 * math.sin(a0)), (0.5 + 0.5 * math.cos(a1), 0.5 + 0.5 * math.sin(a1)))
                heat_uvs = ((u, 0.5), (u, 0.5 + 0.5 * math.cos(a0)), (u, 0.5 + 0.5 * math.cos(a1)))
                if endpoint == -1:
                    vertices, uvs, heat_uvs = tuple(reversed(vertices)), tuple(reversed(uvs)), tuple(reversed(heat_uvs))
                builder.face(vertices, uvs, heat_uvs, smooth=False)


def _reference_quality(props, cycles, style, point_count, closed):
    """Reserve enough crown samples for a curved groove, within the same budget.

    Three quarters of each ring describe the visible crown.  The remaining
    quarter closes the shallow underside.  Whole pattern repeats are sampled
    evenly whenever the input-path detail and vertex budget permit it.
    """
    radial = int(_clamp(int(getattr(props, "radial_segments", 16)), 8, 48))
    quality = getattr(props, "resolution", "BALANCED")
    if quality == "DRAFT":
        radial = max(12, min(16, radial))
        samples = 24 if style == "STACKED_DIMES" else 12
    elif quality == "HIGH":
        radial = min(48, max(32, radial + radial // 2))
        samples = 64 if style == "STACKED_DIMES" else 40
    else:
        radial = max(24, radial)
        samples = 40 if style == "STACKED_DIMES" else 24
    radial = min(48, ((radial + 3) // 4) * 4)
    budget = int(getattr(props, "_vertex_budget", _MAX_VERTICES))
    maximum = (budget - (0 if closed else 2)) // radial - (0 if closed else 1)
    sample_cycles = max(1, int(math.ceil(cycles)))
    longitudinal = max(64, sample_cycles * samples, point_count)
    rounded = ((longitudinal + sample_cycles - 1) // sample_cycles) * sample_cycles
    if rounded <= maximum:
        longitudinal = rounded
    else:
        longitudinal = max(1, maximum // sample_cycles) * sample_cycles
        # A very detailed source path takes precedence over alignment to a
        # whole number of samples per ripple.  The profile itself is periodic.
        longitudinal = min(maximum, max(longitudinal, min(point_count, maximum)))
    return radial, longitudinal


def _dime_ridge(phase):
    """Periodic rounded face followed by a narrow, steep trailing groove.

    This is an asymmetric overlapping-scale profile, not the cosine ridge
    used by TIG.  The value and first derivative match at the period boundary.
    """
    position = phase % 1.0
    if position < 0.14:
        return _smoothstep(position / 0.14)
    if position < 0.80:
        return 1.0 - 0.27 * _smoothstep((position - 0.14) / 0.66)
    return 0.73 * (1.0 - _smoothstep((position - 0.80) / 0.20))


def _reference_continuous(builder, data, props, style, cycles):
    """Build the two screenshot-inspired styles as closed, connected skins.

    Smooth Bead has broad melted lobes, a softly rounded crown and shallow
    transitions.  Stacked Dimes has circularly bowed scale faces, crisp rear
    crescents and small shoulder scallops.  No detached overlapping shells or
    tangent displacement are needed, so the underside remains connected.
    """
    source_points, source_normals, closed, distance = data
    radial, longitudinal = _reference_quality(props, cycles, style, len(source_points), closed)
    ring_count = longitudinal if closed else longitudinal + 1
    fractions = [index / longitudinal for index in range(ring_count)]
    points, hints = _sample_data(source_points, source_normals, closed, distance, fractions)
    _tangent, normals, binormals = _frames(points, hints, closed, props)
    width = max(1.0e-6, float(props.width))
    height = max(1.0e-6, float(props.thickness))
    half_width = width * 0.5
    offset = float(getattr(props, "normal_offset", 0.0))
    variation = _clamp(float(getattr(props, "randomness", 0.12)), 0.0, 1.0)
    profile = _clamp(float(getattr(props, "bead_profile", 0.65)), 0.0, 1.0)
    seed = int(getattr(props, "seed", 42))
    noise_width = _Noise(seed + 117, cycles, closed)
    noise_height = _Noise(seed + 137, cycles, closed)
    noise_center = _Noise(seed + 171, cycles, closed)
    upper_count = radial * 3 // 4
    lower_count = radial - upper_count
    angles = [math.pi * side / upper_count for side in range(upper_count)]
    angles.extend(math.pi + math.pi * side / lower_count for side in range(lower_count + 1))
    rings, centers = [], []
    for index, fraction in enumerate(fractions):
        normal, binormal = normals[index], binormals[index]
        n_width = noise_width(fraction)
        n_height = noise_height(fraction)
        n_center = noise_center(fraction)
        center = points[index] + normal * offset
        phase = fraction * cycles
        taper = _taper(fraction, props, closed)
        if style == "SMOOTH_BEAD":
            center += binormal * (n_center * variation * half_width * 0.08 * taper)
        centers.append(center)
        ring = []
        for side in range(radial):
            angle = angles[side]
            lateral, vertical = math.cos(angle), math.sin(angle)
            top = max(0.0, vertical)
            # An actual circular bow puts the sides of each scale behind its
            # center, giving a C-shaped edge when seen from above.
            bow = 1.0 - math.sqrt(max(0.0, 1.0 - 0.96 * lateral * lateral))
            if style == "SMOOTH_BEAD":
                local_phase = phase - (0.09 + profile * 0.15) * bow
                local_phase += n_center * variation * 0.16
                wave = 0.5 + 0.5 * math.cos(math.tau * local_phase)
                lobe = wave * (1.25 - 0.25 * wave)
                depth = 0.26 + 0.20 * profile
                shoulder = 0.11 + 0.08 * profile
                w_scale = (1.0 - shoulder * (1.0 - lobe)) * (1.0 + n_width * variation * 0.22)
                h_scale = (1.0 - depth + depth * lobe) * (1.0 + n_height * variation * 0.28)
                crown = top ** (0.82 + 0.14 * profile)
                underside = vertical * 0.19
            else:
                local_phase = phase - (0.56 + profile * 0.48) * bow
                local_phase += n_center * variation * 0.08
                ridge = _dime_ridge(local_phase)
                depth = 0.24 + 0.20 * profile
                shoulder = (0.035 + 0.045 * profile) * abs(lateral) ** 4
                w_scale = (1.0 - shoulder * (1.0 - ridge)) * (1.0 + n_width * variation * 0.10)
                h_scale = (1.0 - depth + depth * ridge) * (1.0 + n_height * variation * 0.10)
                crown = top ** 0.76
                underside = vertical * 0.18
            local_y = lateral * half_width * w_scale * taper
            # Only the visible crown is scalloped.  The embedded lower skin
            # is smooth and stays connected below every crescent groove.
            local_z = (crown * h_scale if vertical >= 0.0 else underside) * height * taper
            ring.append(builder.vertex(center + binormal * local_y + normal * local_z))
        rings.append(ring)

    for index in range(longitudinal):
        following = (index + 1) % ring_count
        u0, u1 = index / longitudinal, (index + 1) / longitudinal
        for side in range(radial):
            sn = (side + 1) % radial
            a0, a1 = angles[side], angles[side + 1]
            v0, v1 = a0 / math.tau, a1 / math.tau
            h0, h1 = 0.5 + 0.5 * math.cos(a0), 0.5 + 0.5 * math.cos(a1)
            builder.face(
                (rings[index][side], rings[following][side], rings[following][sn], rings[index][sn]),
                ((u0, v0), (u1, v0), (u1, v1), (u0, v1)),
                ((u0, h0), (u1, h0), (u1, h1), (u0, h1)),
            )
    if not closed:
        for endpoint in (0, -1):
            cap_center = builder.vertex(centers[endpoint])
            u = 0.0 if endpoint == 0 else 1.0
            for side in range(radial):
                sn = (side + 1) % radial
                a0, a1 = angles[side], angles[side + 1]
                vertices = (cap_center, rings[endpoint][side], rings[endpoint][sn])
                uvs = ((0.5, 0.5), (0.5 + 0.5 * math.cos(a0), 0.5 + 0.5 * math.sin(a0)), (0.5 + 0.5 * math.cos(a1), 0.5 + 0.5 * math.sin(a1)))
                heat_uvs = ((u, 0.5), (u, 0.5 + 0.5 * math.cos(a0)), (u, 0.5 + 0.5 * math.cos(a1)))
                if endpoint == -1:
                    vertices, uvs, heat_uvs = tuple(reversed(vertices)), tuple(reversed(uvs)), tuple(reversed(heat_uvs))
                builder.face(vertices, uvs, heat_uvs, smooth=False)


def _bead(builder, center, tangent, normal, binormal, rx, ry, rz, radial, latitude, fraction, path_length, bend, dimple):
    """A closed bead with one vertex at each pole and no collapsed quad rings."""
    upper = builder.vertex(center + normal * (rz * (1.0 - dimple)))
    lower = builder.vertex(center - normal * (rz * 0.30))
    rings = []
    heat_values = {}
    for level in range(1, latitude):
        phi = math.pi * level / latitude
        sin_phi, cos_phi = math.sin(phi), math.cos(phi)
        ring = []
        for side in range(radial):
            angle = math.tau * side / radial
            forward = math.cos(angle) * sin_phi
            lateral = math.sin(angle) * sin_phi
            z = cos_phi * rz
            if cos_phi >= 0.0:
                z -= dimple * rz * max(0.0, cos_phi) ** 8
            else:
                z *= 0.30
            shift = -bend * rx * lateral * lateral
            vertex = builder.vertex(center + tangent * (forward * rx + shift) + binormal * (lateral * ry) + normal * z)
            ring.append(vertex)
            heat_values[vertex] = (fraction + (forward * rx + shift) / path_length, 0.5 + 0.5 * lateral)
        rings.append(ring)
    heat_values[upper] = heat_values[lower] = (fraction, 0.5)
    for side in range(radial):
        sn = (side + 1) % radial
        v0, v1 = side / radial, (side + 1) / radial
        face = (upper, rings[0][side], rings[0][sn])
        builder.face(face, (((v0 + v1) * 0.5, 0), (v0, 1 / latitude), (v1, 1 / latitude)), [heat_values[v] for v in face])
        for level in range(len(rings) - 1):
            p0, p1 = (level + 1) / latitude, (level + 2) / latitude
            face = (rings[level][side], rings[level + 1][side], rings[level + 1][sn], rings[level][sn])
            builder.face(face, ((v0, p0), (v0, p1), (v1, p1), (v1, p0)), [heat_values[v] for v in face])
        face = (lower, rings[-1][sn], rings[-1][side])
        builder.face(face, (((v0 + v1) * 0.5, 1), (v1, 1 - 1 / latitude), (v0, 1 - 1 / latitude)), [heat_values[v] for v in face])


def _discrete(builder, data, props, style, cycles):
    source_points, source_normals, closed, distance = data
    radial, _longitudinal = _quality(props, cycles)
    latitude = max(6, radial // 2)
    budget = int(getattr(props, "_vertex_budget", _MAX_VERTICES))
    while cycles * (radial * (latitude - 1) + 2) > budget and radial > 8:
        radial -= 2
        latitude = max(6, radial // 2)
    if cycles * (radial * (latitude - 1) + 2) > budget:
        raise ValueError("Too many beads for the mesh budget; increase ripple distance or stitch gap.")
    width = max(1.0e-6, float(props.width))
    height = max(1.0e-6, float(props.thickness))
    rx = width * (0.52 if style == "SPOT" else 0.44)
    advanced = getattr(props, "stitch_enabled", False) or getattr(props, "density_mode", "COUNT") == "DISTANCE"
    start_margin = end_margin = None
    if advanced and not closed:
        metric = getattr(props, "_metric_matrix", None)
        tangents = _tangents(source_points, closed)
        start_stretch = (metric.to_3x3() @ tangents[0]).length if metric is not None else 1.0
        end_stretch = (metric.to_3x3() @ tangents[-1]).length if metric is not None else 1.0
        variation = _clamp(float(getattr(props, "randomness", 0.12)), 0.0, 1.0)
        profile = _clamp(float(getattr(props, "bead_profile", 0.65)), 0.0, 1.0)
        bend = 0.20 + profile * 0.55 if style == "BEAD" else 0.0
        envelope = (1.0 + variation * 0.12) * (bend + 1.0 / (4.0 * bend) if bend > 0.5 else 1.0)
        if getattr(props, "stitch_enabled", False):
            # The complete asymmetric, jittered bead stays inside its section,
            # including when the weld object has unapplied nonuniform scale.
            rx = min(rx, distance[-1] * 0.48 / (envelope * max(start_stretch, end_stretch, 1e-12)))
        start_margin = min(0.49, rx * envelope * start_stretch / distance[-1])
        end_margin = min(0.49, rx * envelope * end_stretch / distance[-1])
    ry = width * 0.50
    rz = height * (0.58 if style == "SPOT" else 0.90)
    margin = min(0.40, rx / distance[-1]) if not closed else 0.0
    if closed:
        fractions = [index / cycles for index in range(cycles)]
    elif cycles == 1:
        fractions = [0.5]
    elif start_margin is not None:
        fractions = [start_margin + (1.0 - start_margin - end_margin) * index / max(1, cycles - 1) for index in range(cycles)]
    else:
        fractions = [margin + (1.0 - margin * 2.0) * index / max(1, cycles - 1) for index in range(cycles)]
    points, hints = _sample_data(source_points, source_normals, closed, distance, fractions)
    # Derive tangents from the actual source path, not chords between beads.
    # This also gives a single spot the correct orientation at the midpoint.
    _unused, tangent_hints = _sample_data(source_points, _tangents(source_points, closed), closed, distance, fractions)
    tangents, normals, binormals = _frames(points, hints, closed, props, tangent_hints)
    rng = random.Random(int(getattr(props, "seed", 42)))
    variation = _clamp(float(getattr(props, "randomness", 0.12)), 0.0, 1.0)
    profile = _clamp(float(getattr(props, "bead_profile", 0.65)), 0.0, 1.0)
    offset = float(getattr(props, "normal_offset", 0.0))
    for index, fraction in enumerate(fractions):
        jitter = rng.uniform(-1.0, 1.0) * variation
        scale = _taper(fraction, props, closed)
        center = points[index] + normals[index] * offset
        _bead(
            builder, center, tangents[index], normals[index], binormals[index],
            rx * (1.0 + jitter * 0.12) * scale,
            ry * (1.0 + jitter * 0.10) * scale,
            rz * (1.0 + jitter * 0.15) * scale,
            radial, latitude, fraction, distance[-1],
            (0.20 + profile * 0.55) if style == "BEAD" else 0.0,
            (0.12 + profile * 0.25) if style == "SPOT" else 0.0,
        )


def _copied_props(props, **changes):
    if hasattr(props, "bl_rna"):
        values = {name: getattr(props, name) for name in props.bl_rna.properties.keys()
                  if name != "rna_type"}
    else:
        values = dict(vars(props))
    values.update(changes)
    return SimpleNamespace(**values)


def metric_path_length(path, metric_matrix=None):
    """Polyline arclength in scene world units when a matrix is supplied."""
    return _path_data(path, metric_matrix)[3][-1]


def pattern_cycles(path, props, metric_matrix=None):
    """Return repeats, keeping open distance-mode patterns at their chosen pitch.

    Closed loops optionally fit a whole number of repeats to remove the closing
    discontinuity. The actual fitted distance is exposed on the result mesh.
    A requested pitch that exceeds the safe pattern budget is rejected instead
    of silently turning into a different spacing.
    """
    if getattr(props, "density_mode", "COUNT") != "DISTANCE":
        count = max(1, int(getattr(props, "pattern_count", 36)))
        spacing = max(0.10, float(getattr(props, "spacing", 0.75)))
        result = int(_clamp(round(count / spacing), 1, 400))
        return max(3, result) if path.closed else result
    distance = float(getattr(props, "ripple_distance", 0.002))
    if not math.isfinite(distance) or distance <= 0.0:
        raise ValueError("Ripple distance must be a finite positive length.")
    total = metric_path_length(path, metric_matrix)
    cycles = total / distance
    if cycles > 2000:
        raise ValueError("More than 2,000 ripples requested. Increase Ripple Distance or shorten the path.")
    if path.closed and getattr(props, "density_fit_loop", True):
        return max(1, int(round(cycles)))
    if getattr(props, "weld_style", "TIG") in {"SPOT", "BEAD"}:
        return max(1, int(round(cycles)))
    return max(1.0e-12, cycles)


def _point_at_metric(data, position):
    points, normals, closed, distance = data
    total = distance[-1]
    if closed:
        position %= total
    else:
        position = _clamp(position, 0.0, total)
    index = min(len(distance) - 2, max(0, bisect_right(distance, position) - 1))
    following = (index + 1) % len(points)
    span = distance[index + 1] - distance[index]
    blend = (position - distance[index]) / max(span, _EPS)
    point = points[index].lerp(points[following], blend)
    normal = _safe_unit(normals[index].lerp(normals[following], blend), normals[index]) if normals else None
    return point, normal


def _slice_metric(data, start, end, label):
    from .pathing import WeldPath
    points, normals, closed, distance = data
    total = distance[-1]
    positions = [start]
    for turn in range(int(math.floor(start / total)), int(math.floor(end / total)) + 1):
        for offset in distance[:-1] if closed else distance:
            value = offset + turn * total
            if start + _EPS < value < end - _EPS:
                positions.append(value)
    positions.append(end)
    positions = sorted(set(positions))
    result_points, result_normals = [], []
    for position in positions:
        point, normal = _point_at_metric(data, position)
        result_points.append(point)
        if normal is not None:
            result_normals.append(normal)
    return WeldPath(result_points, result_normals, False, label)


def stitch_paths(path, props, metric_matrix=None):
    """Return independent local-space segments, measured with world arclength.

    Positive Offset advances the pattern along the path. On a loop, active
    portions touching either side of its origin are merged into one wrapped
    segment, so there is no artificial cap at the coordinate seam.
    """
    if not getattr(props, "stitch_enabled", False):
        return [path]
    length = float(getattr(props, "stitch_length", 0.03))
    gap = float(getattr(props, "stitch_gap", 0.02))
    phase = float(getattr(props, "stitch_offset", 0.0))
    if not all(math.isfinite(value) for value in (length, gap, phase)) or length <= 0 or gap < 0:
        raise ValueError("Stitch length must be positive and gap must be zero or greater.")
    if gap <= _EPS:
        return [path]
    data = _path_data(path, metric_matrix)
    total = data[3][-1]
    epsilon = max(_EPS, total * 1.0e-7)
    variation = _clamp(float(getattr(props, "stitch_variation", 0.0)), 0.0, 0.45)
    rng = random.Random(int(getattr(props, "seed", 42)) + 1831)
    period = length + gap
    cursor = (phase % period) - period
    intervals = []
    iterations = 0
    while cursor < total - epsilon:
        span = length * (1.0 + variation * rng.uniform(-1.0, 1.0))
        left, right = max(0.0, cursor), min(total, cursor + span)
        if right - left > epsilon:
            intervals.append((left, right))
        cursor += span + gap
        iterations += 1
        if iterations > 1024 or len(intervals) > 128:
            raise ValueError("More than 128 stitch sections requested. Increase Length or Gap.")
    if not intervals:
        raise ValueError("This stitch offset places the entire path inside a gap. Adjust Offset or Length.")
    if data[2] and len(intervals) > 1 and intervals[0][0] <= epsilon and intervals[-1][1] >= total - epsilon:
        wrapped = (intervals[-1][0], total + intervals[0][1])
        intervals = intervals[1:-1] + [wrapped]
    return [_slice_metric(data, left, right, path.label + " / Stitch " + str(index + 1))
            for index, (left, right) in enumerate(intervals)]


def generate_weld_mesh(path, props, mesh_name="ProWeld_Mesh", metric_matrix=None):
    """Build an independent mesh; legacy count mode preserves v1.2 geometry.

    For physical density/stitch lengths, metric_matrix is the weld's world
    matrix. Coordinates and cross-section dimensions remain object-local.
    The global vertex limit also covers the sum of all stitch sections.
    """
    style = getattr(props, "weld_style", "TIG")
    if style not in _CONTINUOUS and style not in _REFERENCE_CONTINUOUS and style not in {"SPOT", "BEAD"}:
        raise ValueError("Gaya las tidak dikenal: {}".format(style))
    stitched = bool(getattr(props, "stitch_enabled", False))
    physical = getattr(props, "density_mode", "COUNT") == "DISTANCE"
    metric = metric_matrix if stitched or physical else None
    whole_data = _path_data(path, metric)
    whole_length = whole_data[3][-1]
    cycles = pattern_cycles(path, props, metric)
    spans = stitch_paths(path, props, metric)
    if metric is not None:
        props = _copied_props(props, _metric_matrix=metric)
    builder = _Builder()
    per_budget = _MAX_VERTICES // len(spans)
    if per_budget < 400:
        raise ValueError("Too many stitched sections for the mesh budget.")
    for index, span in enumerate(spans):
        data = _path_data(span, metric)
        span_props = props
        span_cycles = cycles
        if stitched and not (len(spans) == 1 and spans[0] is path):
            taper = _clamp(float(getattr(props, "stitch_taper", 0.12)), 0.0, 0.45)
            span_props = _copied_props(props, taper_start=taper, taper_end=taper,
                                       seed=int(getattr(props, "seed", 42)) + index,
                                       _vertex_budget=per_budget)
            span_cycles = (pattern_cycles(span, props, metric) if physical else
                           max(1.0e-12, cycles * data[3][-1] / whole_length))
        if style in {"SPOT", "BEAD"}:
            span_cycles = max(1, int(round(span_cycles)))
        if physical and style not in {"SPOT", "BEAD"}:
            if style in _REFERENCE_CONTINUOUS:
                _radial, samples = _reference_quality(span_props, span_cycles, style, len(data[0]), data[2])
                minimum = 8
            else:
                _radial, samples = _quality(span_props, span_cycles)
                minimum = 6
            if samples + 1e-8 < span_cycles * minimum:
                raise ValueError("Ripple density exceeds the detail budget. Increase Ripple Distance, lower Radial Segments, or use Draft quality.")
        if style in _REFERENCE_CONTINUOUS:
            _reference_continuous(builder, data, span_props, style, span_cycles)
        elif style in _CONTINUOUS:
            _continuous(builder, data, span_props, style, span_cycles)
        else:
            _discrete(builder, data, span_props, style, span_cycles)
        if len(builder.vertices) > _MAX_VERTICES:
            raise ValueError("Weld exceeds 180,000 vertices. Increase ripple distance or stitch gap.")
    mesh = builder.mesh(mesh_name, bool(getattr(props, "use_smooth", True)))
    mesh["pws_pattern_cycles"] = float(cycles)
    mesh["pws_segment_count"] = len(spans)
    mesh["pws_effective_spacing"] = whole_length / max(float(cycles), 1.0e-12)
    return mesh
