# SPDX-License-Identifier: GPL-3.0-or-later
"""Surface snapshots and persistent references for viewport-drawn welds.

The cache owns Python vectors and world-space BVHs only.  Evaluated meshes are
released during construction; ray casts never allocate Blender datablocks or
change the selection.  Draw references are source-local, immutable baselines,
so refreshing does not accumulate smoothing or projection drift.
"""

from dataclasses import dataclass
import json
import math
from statistics import median

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

from .pathing import WeldPath, path_length, resample_path
from .compat import mesh_corner_normal


_MAX_POINTS = 8192
_REFERENCE_VERSION = 1
_MIN_NORMAL_ALIGNMENT = 0.05


@dataclass
class SurfaceHit:
    source: object
    location: Vector
    normal: Vector
    distance: float


@dataclass
class _SurfaceData:
    source: object
    vertices: list
    triangles: list
    flat_normals: list
    corner_normals: list
    components: list
    bvh: object
    diagonal: float
    epsilon: float


def _vector(value, name="coordinate"):
    try:
        result = Vector(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"The drawing contains an invalid {name}.") from exc
    if len(result) != 3 or not all(math.isfinite(component) for component in result):
        raise ValueError(f"The drawing contains an invalid {name}.")
    return result


def _unit(value, fallback=None):
    result = Vector(value)
    if result.length_squared > 1.0e-24:
        result.normalize()
        return result
    return Vector(fallback) if fallback is not None else Vector((0.0, 0.0, 0.0))


def _object_key(obj):
    try:
        if obj is None or obj.type != "MESH" or bpy.data.objects.get(obj.name) != obj:
            return None
        return int(obj.as_pointer())
    except (ReferenceError, AttributeError):
        return None


def _normal_matrix(matrix):
    try:
        return matrix.to_3x3().inverted().transposed()
    except ValueError as exc:
        raise ValueError("A drawing source has zero scale. Restore a non-zero object scale first.") from exc


def _bounds_diagonal(points):
    if not points:
        return 0.0
    low = Vector(tuple(min(point[axis] for point in points) for axis in range(3)))
    high = Vector(tuple(max(point[axis] for point in points) for axis in range(3)))
    return (high - low).length


def _components(vertices, triangles, epsilon):
    """Connect faces across shared edges, including duplicated seam vertices."""
    canonical = {}
    indices = []
    for point in vertices:
        key = tuple(round(component / epsilon) for component in point)
        if key not in canonical:
            canonical[key] = len(canonical)
        indices.append(canonical[key])
    parents = list(range(len(triangles)))

    def find(index):
        while parents[index] != index:
            parents[index] = parents[parents[index]]
            index = parents[index]
        return index

    edges = {}
    for face_index, triangle in enumerate(triangles):
        corners = [indices[index] for index in triangle]
        for offset in range(3):
            first, second = corners[offset], corners[(offset + 1) % 3]
            key = (min(first, second), max(first, second))
            other = edges.get(key)
            if other is None:
                edges[key] = face_index
            else:
                root_a, root_b = find(face_index), find(other)
                if root_a != root_b:
                    parents[root_a] = root_b
    return [find(index) for index in range(len(triangles))]


def _snapshot(source, depsgraph):
    evaluated = source.evaluated_get(depsgraph)
    mesh = None
    try:
        mesh = evaluated.to_mesh()
        if mesh is None or not mesh.polygons:
            raise ValueError(f"{source.name} has no surface to draw on.")
        matrix = evaluated.matrix_world.copy()
        normal_matrix = _normal_matrix(matrix)
        vertices = [matrix @ vertex.co for vertex in mesh.vertices]
        if not all(math.isfinite(component) for point in vertices for component in point):
            raise ValueError(f"{source.name} contains invalid surface coordinates.")
        diagonal = _bounds_diagonal(vertices)
        if diagonal <= 1.0e-10:
            raise ValueError(f"{source.name} has no usable surface area.")
        magnitude = max(abs(component) for point in vertices for component in point)
        epsilon = max(1.0e-9, diagonal * 1.0e-7, magnitude * 8.0e-8)
        # Blender 3.6 exposes split normals on MeshLoop.  4.x computes the
        # equivalent corner data automatically and has no calc_normals_split.
        if hasattr(mesh, "calc_normals_split"):
            mesh.calc_normals_split()
        mesh.calc_loop_triangles()
        triangles = []
        flat_normals = []
        corner_normals = []
        for triangle in mesh.loop_triangles:
            indices = tuple(triangle.vertices)
            first, second, third = (vertices[index] for index in indices)
            normal = (second - first).cross(third - first)
            if normal.length_squared <= epsilon ** 4:
                continue
            normal.normalize()
            polygon = mesh.polygons[triangle.polygon_index]
            outward = _unit(normal_matrix @ polygon.normal)
            if normal.dot(outward) < 0.0:
                normal.negate()
            smooth = None
            if polygon.use_smooth:
                smooth = []
                for vertex_index, loop_index in zip(indices, triangle.loops):
                    local_normal = mesh_corner_normal(mesh, loop_index, vertex_index)
                    transformed = normal_matrix @ local_normal
                    # Preserve inverse-transpose magnitudes until AFTER
                    # interpolation.  Normalizing each corner first distorts
                    # smooth normals under nonuniform scale or parent shear.
                    smooth.append(transformed if transformed.length_squared > 1.0e-24 else normal.copy())
            triangles.append(indices)
            flat_normals.append(normal)
            corner_normals.append(tuple(smooth) if smooth is not None else None)
        if not triangles:
            raise ValueError(f"{source.name} has no non-degenerate surface faces.")
        bvh = BVHTree.FromPolygons(vertices, triangles, all_triangles=True, epsilon=epsilon)
        return _SurfaceData(
            source, vertices, triangles, flat_normals, corner_normals,
            _components(vertices, triangles, epsilon), bvh, diagonal, epsilon,
        )
    finally:
        if mesh is not None:
            evaluated.to_mesh_clear()


def _hit_normal(data, triangle_index, location):
    normal = data.flat_normals[triangle_index]
    corners = data.corner_normals[triangle_index]
    if corners is None:
        return normal.copy()
    first, second, third = (data.vertices[index] for index in data.triangles[triangle_index])
    edge_a, edge_b, offset = second - first, third - first, location - first
    aa, ab, bb = edge_a.dot(edge_a), edge_a.dot(edge_b), edge_b.dot(edge_b)
    ap, bp = edge_a.dot(offset), edge_b.dot(offset)
    denominator = aa * bb - ab * ab
    if abs(denominator) <= 1.0e-30:
        return normal.copy()
    weight_b = (bb * ap - ab * bp) / denominator
    weight_c = (aa * bp - ab * ap) / denominator
    weights = [max(0.0, 1.0 - weight_b - weight_c), max(0.0, weight_b), max(0.0, weight_c)]
    total = sum(weights)
    result = sum((corner * weight for corner, weight in zip(corners, weights)), Vector()) / max(total, 1.0e-20)
    result = _unit(result, normal)
    # A malformed custom normal should not invert the visible surface.
    return result if result.dot(normal) >= 0.0 else -result


class SurfaceCache:
    """One immutable geometry snapshot for each usable original mesh object.

    Invalid/non-mesh sources are skipped.  ``sources`` contains successful
    original objects and ``errors`` contains actionable reasons for rejected
    meshes.  An empty cache is valid and simply returns no hits.
    """

    def __init__(self, sources, depsgraph):
        self.sources = []
        self.errors = []
        self._data = {}
        seen = set()
        for source in sources:
            key = _object_key(source)
            if key is None or key in seen:
                continue
            seen.add(key)
            try:
                data = _snapshot(source, depsgraph)
            except (ValueError, RuntimeError, ReferenceError) as exc:
                self.errors.append(str(exc))
                continue
            self._data[key] = data
            self.sources.append(source)

    def _get(self, source):
        key = _object_key(source)
        return self._data.get(key) if key is not None else None

    def extent(self, source):
        data = self._get(source)
        return data.diagonal if data is not None else 0.0

    @staticmethod
    def _search_distance(data, origin):
        # A sphere centred at any source vertex with radius equal to the
        # bounding-box diagonal contains the entire mesh. This gives a finite
        # search range for any origin, including orthographic viewport rays.
        # Explicit ranges avoid the FLT_MAX default ray issue in Blender 5.3.
        distance = (data.vertices[0] - origin).length + data.diagonal + data.epsilon * 8.0
        return min(1.0e18, max(data.epsilon * 8.0, distance))

    def ray_cast(self, origin, direction, source=None):
        origin = _vector(origin, "ray origin")
        direction = _vector(direction, "ray direction")
        if direction.length_squared <= 1.0e-24:
            return None
        direction.normalize()
        data = self._get(source) if source is not None else None
        records = [data] if data is not None else ([] if source is not None else list(self._data.values()))
        best = None
        for record in records:
            if _object_key(record.source) is None:
                continue
            location, _normal, triangle_index, distance = record.bvh.ray_cast(
                origin, direction, self._search_distance(record, origin),
            )
            if location is None or triangle_index is None or distance is None or distance < 0.0:
                continue
            if best is None or distance < best.distance:
                best = SurfaceHit(record.source, location.copy(), _hit_normal(record, triangle_index, location), float(distance))
        return best

    def _project_details(self, point, source, max_distance=None, normal_hint=None, component=None):
        point = _vector(point)
        data = self._get(source)
        if data is None:
            return None, None
        limit = None
        if max_distance is not None:
            limit = float(max_distance)
            if not math.isfinite(limit) or limit < 0.0:
                raise ValueError("Surface projection distance must be a finite, non-negative value.")
        hint = _unit(_vector(normal_hint, "normal")) if normal_hint is not None else None
        if hint is not None and hint.length_squared < 0.5:
            hint = None
        if limit is None:
            nearest = data.bvh.find_nearest(point, self._search_distance(data, point))
        else:
            nearest = data.bvh.find_nearest(point, min(1.0e30, limit + data.epsilon * 2.0))

        def accepted(candidate):
            location, _normal, triangle_index, distance = candidate
            if location is None or triangle_index is None or distance is None:
                return None
            if limit is not None and distance > limit + data.epsilon * 2.0:
                return None
            if component is not None and data.components[triangle_index] != component:
                return None
            normal = _hit_normal(data, triangle_index, location)
            if hint is not None and normal.dot(hint) < _MIN_NORMAL_ALIGNMENT:
                return None
            return SurfaceHit(source, location.copy(), normal, float(distance)), triangle_index

        result = accepted(nearest)
        if result is not None:
            return result
        if nearest[0] is None:
            return None, None
        # Look for the nearest compatible face when a thin shell's opposite
        # side (or a different connected island) was the geometric nearest.
        search_radius = limit if limit is not None else data.diagonal + float(nearest[3]) + data.epsilon
        candidates = data.bvh.find_nearest_range(point, min(1.0e30, search_radius + data.epsilon * 2.0))
        best = None
        for candidate in candidates:
            result = accepted(candidate)
            if result is not None and (best is None or result[0].distance < best[0].distance):
                best = result
        return best if best is not None else (None, None)

    def project(self, point, source, max_distance=None, normal_hint=None):
        """Nearest compatible surface point; hints reject opposite shell faces."""
        return self._project_details(point, source, max_distance, normal_hint)[0]


def _clean_stroke(points, normals, closed, epsilon):
    if len(points) > _MAX_POINTS:
        raise ValueError("The stroke is too dense. Draw shorter strokes before creating the welds.")
    if normals and len(normals) != len(points):
        raise ValueError("Each drawing point must have a matching surface normal.")
    cleaned_points = []
    cleaned_normals = []
    for index, point in enumerate(points):
        point = _vector(point)
        normal = _unit(_vector(normals[index], "normal")) if normals else Vector()
        if cleaned_points and (point - cleaned_points[-1]).length <= epsilon:
            if normals:
                cleaned_normals[-1] = _unit(cleaned_normals[-1] + normal, cleaned_normals[-1])
            continue
        cleaned_points.append(point)
        if normals:
            cleaned_normals.append(normal)
    if closed and len(cleaned_points) > 1 and (cleaned_points[0] - cleaned_points[-1]).length <= epsilon:
        cleaned_points.pop()
        if cleaned_normals:
            last = cleaned_normals.pop()
            cleaned_normals[0] = _unit(cleaned_normals[0] + last, cleaned_normals[0])
    if len(cleaned_points) < (3 if closed else 2):
        raise ValueError("Draw a longer stroke with at least two distinct points, or three for a loop.")
    path = WeldPath(cleaned_points, cleaned_normals, bool(closed))
    if path_length(path) <= epsilon * 8.0:
        raise ValueError("The stroke is too short to create a weld.")
    return path


def _project_path(path, source, cache, distance, component=None):
    data = cache._get(source)
    if data is None:
        raise ValueError("The drawing source is unavailable or has no usable surface.")
    points, normals = [], []
    expected = component
    for index, point in enumerate(path.points):
        hint = path.normals[index] if path.normals else None
        hit, triangle_index = cache._project_details(point, source, distance, hint, expected)
        if hit is None:
            raise ValueError("The stroke leaves its surface or crosses a gap. Draw separate strokes on each surface.")
        current = data.components[triangle_index]
        if expected is None:
            expected = current
        elif current != expected:
            raise ValueError("The stroke crosses disconnected surface pieces. Draw them as separate strokes.")
        points.append(hit.location)
        normals.append(hit.normal)
    return WeldPath(points, normals, path.closed, path.label), expected


def _smooth_stroke(path, smoothing):
    if smoothing <= 0.0 or len(path.points) < 3:
        return path
    points = [point.copy() for point in path.points]
    normals = [normal.copy() for normal in path.normals]
    # A small Taubin pair reduces input jitter with much less shrinkage than
    # repeated averaging.  Open endpoints are preserved in both passes.
    for factor in (0.45 * smoothing, -0.47 * smoothing):
        previous = points
        points = []
        for index, point in enumerate(previous):
            if not path.closed and index in (0, len(previous) - 1):
                points.append(point.copy())
            else:
                neighbors = (previous[index - 1] + previous[(index + 1) % len(previous)]) * 0.5
                points.append(point + (neighbors - point) * factor)
    return WeldPath(points, normals, path.closed, path.label)


def _validate_surface_segments(path, source, cache, component):
    """Do not turn a surface hole or a missed stroke into a straight bridge."""
    data = cache._get(source)
    count = len(path.points)
    edge_count = count if path.closed else count - 1
    for index in range(edge_count):
        next_index = (index + 1) % count
        begin, end = path.points[index], path.points[next_index]
        distance = (end - begin).length
        if distance <= data.epsilon * 4.0:
            continue
        normal_a, normal_b = path.normals[index], path.normals[next_index]
        if normal_a.dot(normal_b) < -0.95:
            raise ValueError("The stroke turns around an edge too abruptly. Use separate strokes for opposite surfaces.")
        limit = max(data.epsilon * 12.0, distance * 0.22)
        for factor in (0.25, 0.5, 0.75):
            point = begin.lerp(end, factor)
            hint = _unit(normal_a.lerp(normal_b, factor), normal_a)
            hit, _triangle = cache._project_details(point, source, limit, hint, component)
            if hit is None:
                raise ValueError("The stroke bridges a surface gap or a sharp fold. Split it into separate strokes.")


def make_draw_path(points, normals, source, cache, samples=96, smoothing=0.3, closed=False, label="Drawn seam"):
    """Create a full, untrimmed drawing path constrained to one source surface.

    Smoothing never changes the open endpoints.  Every output point is
    projected again after sampling, and all interpolation segments are checked
    for gaps.  A failed or ambiguous stroke raises ``ValueError`` before any
    weld object is created.
    """
    data = cache._get(source)
    if data is None:
        raise ValueError("The drawing source is unavailable or has no usable surface.")
    smoothing = float(smoothing)
    if not math.isfinite(smoothing):
        raise ValueError("Drawing smoothing must be a finite value.")
    smoothing = max(0.0, min(1.0, smoothing))
    stroke = _clean_stroke(points, normals, bool(closed), data.epsilon * 4.0)
    stroke.label = str(label)
    # Inputs are ray hits.  A tiny allowance covers float precision without
    # accepting an arbitrary free-space stroke as a surface drawing.
    input_limit = max(data.epsilon * 32.0, data.diagonal * 0.002)
    stroke, component = _project_path(stroke, source, cache, input_limit)
    segment_lengths = [(stroke.points[index] - stroke.points[index - 1]).length for index in range(1, len(stroke.points))]
    if stroke.closed:
        segment_lengths.append((stroke.points[0] - stroke.points[-1]).length)
    projection_limit = max(data.epsilon * 32.0, min(data.diagonal * 0.12, max(segment_lengths) * 0.32))
    sampled = resample_path(stroke, max(3 if closed else 2, min(_MAX_POINTS, int(samples))))
    smoothed = _smooth_stroke(sampled, smoothing)
    projected, component = _project_path(smoothed, source, cache, projection_limit, component)
    if not closed:
        projected.points[0] = stroke.points[0].copy()
        projected.points[-1] = stroke.points[-1].copy()
        projected.normals[0] = stroke.normals[0].copy()
        projected.normals[-1] = stroke.normals[-1].copy()
    # Projection onto a border may collapse several samples onto one point.
    # Remove those zero-length segments before the geometry builder sees them.
    result = _clean_stroke(projected.points, projected.normals, closed, data.epsilon * 2.0)
    result.label = str(label)
    _validate_surface_segments(result, source, cache, component)
    return result


def _source_local_extent(source, fallback):
    try:
        result = _bounds_diagonal([Vector(corner) for corner in source.bound_box])
        return result if math.isfinite(result) and result > 1.0e-10 else fallback
    except (ReferenceError, AttributeError, TypeError):
        return fallback


def _matrix_stretch(matrix):
    """Conservative local-to-world distance scaling, including parent shear."""
    linear = matrix.to_3x3()
    # The Frobenius norm bounds the maximum singular value without a dependency
    # on numpy.  It is exact for a one-axis scale and conservative otherwise.
    return math.sqrt(sum(component * component for row in linear for component in row))


def store_draw_reference(weld, world_path, source):
    """Store the initial source-local drawing once; refresh never rewrites it."""
    if _object_key(source) is None:
        raise ValueError("The drawing source is unavailable.")
    if weld is None:
        raise ValueError("There is no weld object for the drawing reference.")
    if weld.get("pws_draw_reference"):
        raise ValueError("This weld already has a drawing reference. Draw a new stroke to replace it.")
    matrix = source.matrix_world.copy()
    try:
        inverse = matrix.inverted()
    except ValueError as exc:
        raise ValueError("The source has zero scale; its drawing reference cannot be stored.") from exc
    normal_to_local = matrix.to_3x3().transposed()
    local_points = [inverse @ _vector(point) for point in world_path.points]
    local_normals = [_unit(normal_to_local @ _vector(normal, "normal")) for normal in world_path.normals]
    span = _bounds_diagonal(local_points)
    epsilon = max(1.0e-10, span * 1.0e-8)
    clean = _clean_stroke(local_points, local_normals, world_path.closed, epsilon)
    extent = _source_local_extent(source, max(span, epsilon * 16.0))
    lengths = [(clean.points[index] - clean.points[index - 1]).length for index in range(1, len(clean.points))]
    typical_step = median(lengths) if lengths else span
    # Save a bound based on the ORIGINAL geometry/stroke, rather than the new
    # mesh's bounds after an arbitrary replacement.  Normal object transforms
    # are applied to the reference itself and do not consume this allowance.
    projection_limit = max(
        epsilon * 64.0,
        min(extent * 0.035, max(span * 0.15, typical_step * 3.0)),
        span * 0.025,
    )
    reference = {
        "version": _REFERENCE_VERSION,
        "source_name": source.name,
        "label": str(world_path.label),
        "closed": bool(clean.closed),
        "points": [list(point) for point in clean.points],
        "normals": [list(normal) for normal in clean.normals],
        "projection_limit_local": float(projection_limit),
    }
    weld["pws_draw_reference"] = json.dumps(reference, separators=(",", ":"), allow_nan=False)


def refresh_draw_path(weld, source, depsgraph, max_distance=None):
    """Reproject the immutable local drawing onto the current evaluated source."""
    if _object_key(source) is None:
        raise ValueError("The original drawing source is unavailable. Draw a new seam.")
    try:
        reference = json.loads(weld.get("pws_draw_reference", ""))
        if not isinstance(reference, dict) or reference.get("version") != _REFERENCE_VERSION:
            raise ValueError("Unsupported drawing reference")
        local_points = reference["points"]
        local_normals = reference.get("normals", [])
        clean = _clean_stroke(local_points, local_normals, bool(reference.get("closed", False)), 1.0e-10)
        local_limit = float(reference["projection_limit_local"])
        if not math.isfinite(local_limit) or local_limit <= 0.0:
            raise ValueError("Invalid drawing distance")
        label = str(reference.get("label", "Drawn seam"))
    except (ValueError, TypeError, KeyError, AttributeError, OverflowError) as exc:
        raise ValueError("The saved drawing reference is damaged. Draw a new seam from the source.") from exc
    cache = SurfaceCache([source], depsgraph)
    data = cache._get(source)
    if data is None:
        reason = cache.errors[0] if cache.errors else "The source no longer has a usable surface."
        raise ValueError(reason)
    matrix = source.evaluated_get(depsgraph).matrix_world.copy()
    normal_matrix = _normal_matrix(matrix)
    world = WeldPath(
        [matrix @ point for point in clean.points],
        [_unit(normal_matrix @ normal) for normal in clean.normals],
        clean.closed,
        label,
    )
    if max_distance is None:
        limit = local_limit * _matrix_stretch(matrix)
    else:
        limit = float(max_distance)
        if not math.isfinite(limit) or limit < 0.0:
            raise ValueError("Refresh distance must be a finite, non-negative value.")
    try:
        projected, component = _project_path(world, source, cache, max(limit, data.epsilon * 8.0))
        result = _clean_stroke(projected.points, projected.normals, projected.closed, data.epsilon * 2.0)
        result.label = label
        _validate_surface_segments(result, source, cache, component)
    except ValueError as exc:
        raise ValueError(
            "The source changed too far from the saved drawing or no longer has a continuous surface. "
            "Draw a new seam for this shape."
        ) from exc
    return result
