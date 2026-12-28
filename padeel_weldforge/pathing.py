# SPDX-License-Identifier: GPL-3.0-or-later
"""Source paths for PadeeL-WeldForge.

Paths are independent snapshots in world coordinates.  A cyclic path never
repeats its first point.  Extraction always returns the complete source; only
``resample_path`` applies a centered length trim.  No operator or selection
changes are used here.
"""

from bisect import bisect_right
from collections import defaultdict
from dataclasses import dataclass, field
import math

import bpy
import bmesh
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree


@dataclass
class WeldPath:
    points: list
    normals: list = field(default_factory=list)
    closed: bool = False
    label: str = "Seam"


def _unit(vector, fallback=None):
    result = Vector(vector)
    if result.length_squared > 1.0e-20:
        result.normalize()
        return result
    return Vector(fallback) if fallback is not None else Vector((0.0, 0.0, 0.0))


def _finite_vector(vector):
    result = Vector(vector).to_3d()
    if not all(math.isfinite(component) for component in result):
        raise ValueError("The source contains an invalid coordinate.")
    return result


def _normal_matrix(matrix):
    try:
        return matrix.to_3x3().inverted().transposed()
    except ValueError as exc:
        raise ValueError("A source has zero scale. Restore a non-zero object scale first.") from exc


def _copy_clean_path(path):
    """Copy and remove zero-length consecutive edges without editing a source."""
    raw = [_finite_vector(point) for point in path.points]
    if not raw:
        raise ValueError("The source path is empty.")
    if path.normals and len(path.normals) != len(raw):
        raise ValueError("Each source path point must have one surface normal.")
    normals = [_unit(_finite_vector(normal)) for normal in path.normals]
    span = max((point - raw[0]).length for point in raw)
    epsilon = max(1.0e-10, span * 1.0e-8)
    points = []
    kept_normals = []
    for index, point in enumerate(raw):
        if points and (point - points[-1]).length <= epsilon:
            if normals:
                kept_normals[-1] = _unit(kept_normals[-1] + normals[index], kept_normals[-1])
            continue
        points.append(point.copy())
        if normals:
            kept_normals.append(normals[index].copy())
    if path.closed and len(points) > 1 and (points[-1] - points[0]).length <= epsilon:
        points.pop()
        if kept_normals:
            last_normal = kept_normals.pop()
            kept_normals[0] = _unit(kept_normals[0] + last_normal, kept_normals[0])
    minimum = 3 if path.closed else 2
    if len(points) < minimum:
        raise ValueError("A weld needs at least two distinct points, or three for a closed loop.")
    return WeldPath(points, kept_normals, bool(path.closed), str(path.label))


def path_length(path):
    """Return polyline arclength, including the closing edge of a loop."""
    points = path.points
    if len(points) < 2:
        return 0.0
    result = sum((Vector(points[i]) - Vector(points[i - 1])).length for i in range(1, len(points)))
    if path.closed:
        result += (Vector(points[0]) - Vector(points[-1])).length
    return result


def resample_path(path, count, length_scale=1.0, reverse=False):
    """Uniformly sample arclength and, optionally, trim once from both ends.

    Full loops have ``count`` distinct samples.  Trimming a loop opens it; its
    new endpoints lie either side of the original loop seam.  Input vectors and
    normals are copied.  Surface normals are interpolated and normalized.
    """
    source = _copy_clean_path(path)
    scale = float(length_scale)
    if not math.isfinite(scale) or scale <= 0.0:
        raise ValueError("Length must be greater than zero.")
    scale = min(1.0, scale)
    closed = source.closed and scale >= 1.0 - 1.0e-9
    count = max(3 if closed else 2, min(8192, int(count)))
    points = source.points
    segment_count = len(points) if source.closed else len(points) - 1
    accumulated = [0.0]
    for i in range(segment_count):
        accumulated.append(accumulated[-1] + (points[(i + 1) % len(points)] - points[i]).length)
    total = accumulated[-1]
    if total <= 1.0e-10:
        raise ValueError("The source path has no usable length.")
    usable = total * scale
    begin = (total - usable) * 0.5
    result_points = []
    result_normals = []
    divisor = count if closed else count - 1
    for index in range(count):
        distance = begin + usable * index / divisor
        segment = min(segment_count - 1, max(0, bisect_right(accumulated, distance) - 1))
        next_index = (segment + 1) % len(points)
        edge_length = accumulated[segment + 1] - accumulated[segment]
        factor = max(0.0, min(1.0, (distance - accumulated[segment]) / max(edge_length, 1.0e-20)))
        result_points.append(points[segment].lerp(points[next_index], factor))
        if source.normals:
            first = source.normals[segment]
            second = source.normals[next_index]
            result_normals.append(_unit(first.lerp(second, factor), first if factor < 0.5 else second))
    if reverse:
        if closed:
            result_points = result_points[:1] + list(reversed(result_points[1:]))
            if result_normals:
                result_normals = result_normals[:1] + list(reversed(result_normals[1:]))
        else:
            result_points.reverse()
            result_normals.reverse()
    return WeldPath(result_points, result_normals, closed, source.label)


def _nurbs_knots(point_count, order, cyclic, endpoint, bezier):
    """Blender legacy NURBS knot conventions, including periodic endpoints."""
    repeat = order - 1 if bezier else 1
    head = order - int(cyclic) if endpoint else (min(2, repeat) if bezier else 1)
    tail = 2 * order - 1 if cyclic else (order if endpoint else 0)
    knot_count = point_count + order + (order - 1 if cyclic else 0)
    knots = [0.0] * knot_count
    offset = int(endpoint and cyclic)
    current = float(offset)
    remaining = head
    for index in range(offset, knot_count - tail):
        knots[index] = current
        remaining -= 1
        if remaining == 0:
            current += 1.0
            remaining = repeat
    for index in range(tail):
        knots[knot_count - tail + index] = current + knots[index] - knots[0]
    return knots


def _sample_nurbs(spline, sample_count):
    controls = list(spline.points)
    order = int(spline.order_u)
    if len(controls) < order or order < 2:
        raise ValueError("A NURBS spline needs at least as many control points as its order.")
    cyclic = bool(spline.use_cyclic_u)
    degree = order - 1
    knots = _nurbs_knots(len(controls), order, cyclic, spline.use_endpoint_u, spline.use_bezier_u)
    weighted = []
    for point in controls:
        weight = float(point.co.w)
        weighted.append(Vector((point.co.x * weight, point.co.y * weight, point.co.z * weight, weight)))
    if cyclic:
        weighted.extend(point.copy() for point in weighted[:degree])
    first = knots[degree]
    last = knots[len(weighted)]
    if last <= first:
        raise ValueError("This NURBS knot setup has no usable span. Check its order and endpoint settings.")
    resolution = max(2, int(spline.resolution_u))
    total = min(16384, max(sample_count * 4, len(controls) * resolution))
    result = []
    for index in range(total):
        value = first + (last - first) * index / (total if cyclic else total - 1)
        span = min(len(weighted) - 1, max(degree, bisect_right(knots, value) - 1))
        work = [weighted[span - degree + j].copy() for j in range(order)]
        for level in range(1, order):
            for j in range(degree, level - 1, -1):
                knot_index = span - degree + j
                denominator = knots[j + 1 + span - level] - knots[knot_index]
                factor = (value - knots[knot_index]) / denominator if denominator > 1.0e-15 else 0.0
                work[j] = work[j - 1].lerp(work[j], factor)
        value4 = work[degree]
        if abs(value4.w) <= 1.0e-12:
            raise ValueError("A NURBS spline has zero total weight at a sampled point.")
        result.append(value4.xyz / value4.w)
    return result


def extract_curve_paths(obj, sample_count=96):
    """Read every POLY, BEZIER and NURBS spline independently of curve bevel.

    Spline control data is read directly; an existing bevel object, extrusion or
    fill cannot divert the seam onto a generated surface edge.  Mesh-producing
    curve modifiers are intentionally not treated as centerlines.
    """
    if obj is None or obj.type != "CURVE":
        raise ValueError("Choose a Curve object as the source.")
    paths = []
    matrix = obj.matrix_world.copy()
    for spline_index, spline in enumerate(obj.data.splines):
        points = []
        cyclic = bool(spline.use_cyclic_u)
        if spline.type == "POLY":
            points = [point.co.xyz.copy() for point in spline.points]
        elif spline.type == "BEZIER":
            controls = list(spline.bezier_points)
            segment_count = len(controls) if cyclic else len(controls) - 1
            if segment_count < 1:
                continue
            steps = max(3, int(spline.resolution_u), math.ceil(sample_count * 4 / segment_count))
            steps = min(256, steps)
            for segment in range(segment_count):
                start = controls[segment]
                end = controls[(segment + 1) % len(controls)]
                for index in range(steps):
                    t = index / steps
                    one_minus = 1.0 - t
                    points.append(
                        start.co * (one_minus ** 3)
                        + start.handle_right * (3.0 * one_minus * one_minus * t)
                        + end.handle_left * (3.0 * one_minus * t * t)
                        + end.co * (t ** 3)
                    )
            if not cyclic:
                points.append(controls[-1].co.copy())
        elif spline.type == "NURBS":
            if len(spline.points) < 2:
                continue
            points = _sample_nurbs(spline, max(3, int(sample_count)))
        else:
            continue
        if len(points) < (3 if cyclic else 2):
            continue
        path = WeldPath([matrix @ point for point in points], closed=cyclic, label=f"{obj.name} / Spline {spline_index + 1}")
        try:
            paths.append(resample_path(path, sample_count))
        except ValueError as exc:
            raise ValueError(f"Spline {spline_index + 1}: {exc}") from exc
    if not paths:
        raise ValueError("The curve has no usable spline. Add at least two distinct control points.")
    return paths


def _walk_graph(adjacency, reject_branches=False):
    """Return ordered vertex chains and closed flags, never joining components."""
    branches = [index for index, neighbors in adjacency.items() if len(neighbors) > 2]
    if reject_branches and branches:
        raise ValueError("The selected edges branch. Select separate unbranched chains or closed loops.")
    used = set()
    paths = []

    def edge_key(a, b):
        return (min(a, b), max(a, b))

    def walk(start, following):
        chain = [start]
        previous, current = start, following
        used.add(edge_key(previous, current))
        while True:
            if current == start:
                return chain, True
            chain.append(current)
            if len(adjacency[current]) != 2:
                return chain, False
            options = [item for item in sorted(adjacency[current]) if edge_key(current, item) not in used]
            if not options:
                return chain, False
            previous, current = current, options[0]
            used.add(edge_key(previous, current))

    for start in sorted(adjacency):
        if len(adjacency[start]) == 2:
            continue
        for following in sorted(adjacency[start]):
            if edge_key(start, following) not in used:
                paths.append(walk(start, following))
    for start in sorted(adjacency):
        for following in sorted(adjacency[start]):
            if edge_key(start, following) not in used:
                paths.append(walk(start, following))
    return paths


def extract_edge_paths(obj, sample_count=96, edge_keys=None):
    """Extract selected chains/loops, or replay explicitly saved vertex pairs."""
    if obj is None or obj.type != "MESH":
        raise ValueError("Choose a Mesh object and select its edges in Edit Mode.")
    matrix = obj.matrix_world.copy()
    normal_matrix = _normal_matrix(matrix)
    if obj.mode == "EDIT":
        bm = bmesh.from_edit_mesh(obj.data)
        bm.verts.ensure_lookup_table()
        bm.verts.index_update()
        vertices = {vertex.index: matrix @ vertex.co for vertex in bm.verts}
        normals = {vertex.index: _unit(normal_matrix @ vertex.normal) for vertex in bm.verts}
        available = {tuple(sorted((edge.verts[0].index, edge.verts[1].index))) for edge in bm.edges}
        selected = [tuple(sorted((edge.verts[0].index, edge.verts[1].index))) for edge in bm.edges if edge.select and not edge.hide]
    else:
        if edge_keys is None:
            raise ValueError("Enter Edit Mode and select the edges to weld.")
        vertices = {vertex.index: matrix @ vertex.co for vertex in obj.data.vertices}
        normals = {vertex.index: _unit(normal_matrix @ vertex.normal) for vertex in obj.data.vertices}
        available = {tuple(sorted(edge.vertices)) for edge in obj.data.edges}
        selected = []
    if edge_keys is not None:
        selected = []
        for key in edge_keys:
            if len(key) != 2:
                raise ValueError("The saved edge selection is invalid. Select the source edges again.")
            pair = tuple(sorted((int(key[0]), int(key[1]))))
            if pair not in available:
                raise ValueError("The source topology changed. Select the source edges again and generate a new weld.")
            selected.append(pair)
    selected = sorted(set(selected))
    if not selected:
        raise ValueError("No source edges are selected. Select one or more edge chains or loops.")
    adjacency = defaultdict(set)
    for first, second in selected:
        adjacency[first].add(second)
        adjacency[second].add(first)
    paths = []
    for index, (chain, closed) in enumerate(_walk_graph(adjacency, reject_branches=True)):
        path = WeldPath(
            [vertices[item].copy() for item in chain],
            [normals[item].copy() for item in chain],
            closed,
            f"{obj.name} / Edges {index + 1}",
        )
        paths.append(resample_path(path, sample_count))
    return paths, [list(key) for key in selected]


@dataclass
class _Surface:
    vertices: list
    triangles: list
    normals: list
    feature_edges: list
    bvh: object
    epsilon: float


def _surface_snapshot(obj, depsgraph):
    evaluated = obj.evaluated_get(depsgraph)
    mesh = None
    try:
        mesh = evaluated.to_mesh()
        if mesh is None or not mesh.polygons:
            raise ValueError(f"{obj.name} has no mesh surface for a joint.")
        matrix = evaluated.matrix_world.copy()
        normal_matrix = _normal_matrix(matrix)
        vertices = [matrix @ vertex.co for vertex in mesh.vertices]
        bounds_min = Vector(tuple(min(point[axis] for point in vertices) for axis in range(3)))
        bounds_max = Vector(tuple(max(point[axis] for point in vertices) for axis in range(3)))
        extent = (bounds_max - bounds_min).length
        magnitude = max(abs(component) for point in vertices for component in point)
        epsilon = max(1.0e-8, extent * 2.0e-7, magnitude * 1.0e-7)
        polygon_normals = [_unit(normal_matrix @ face.normal) for face in mesh.polygons]
        mesh.calc_loop_triangles()
        triangles = []
        triangle_normals = []
        for triangle in mesh.loop_triangles:
            key = tuple(triangle.vertices)
            a, b, c = (vertices[index] for index in key)
            triangle_normal = (b - a).cross(c - a)
            if triangle_normal.length_squared <= epsilon ** 4:
                continue
            triangle_normal.normalize()
            # Non-planar n-gons have different planes for their triangles.
            # Keep the authored outward direction, including negative scale.
            if triangle_normal.dot(polygon_normals[triangle.polygon_index]) < 0.0:
                triangle_normal.negate()
            triangles.append(key)
            triangle_normals.append(triangle_normal)
        if not triangles:
            raise ValueError(f"{obj.name} has no non-degenerate faces for a joint.")
        edge_faces = defaultdict(list)
        for polygon in mesh.polygons:
            for key in polygon.edge_keys:
                edge_faces[tuple(sorted(key))].append(polygon_normals[polygon.index])
        features = []
        cosine_limit = math.cos(math.radians(25.0))
        for key, face_normals in edge_faces.items():
            if len(face_normals) != 2 or face_normals[0].dot(face_normals[1]) < cosine_limit:
                normal = _unit(sum(face_normals, Vector((0.0, 0.0, 0.0))), face_normals[0])
                features.append((key[0], key[1], normal))
        bvh = BVHTree.FromPolygons(vertices, triangles, all_triangles=True, epsilon=epsilon)
        return _Surface(vertices, triangles, triangle_normals, features, bvh, epsilon)
    finally:
        if mesh is not None:
            evaluated.to_mesh_clear()


def _triangle_plane_points(triangle, origin, normal, epsilon):
    distances = [(point - origin).dot(normal) for point in triangle]
    if min(distances) > epsilon or max(distances) < -epsilon:
        return []
    points = []
    for index, point in enumerate(triangle):
        distance = distances[index]
        if abs(distance) <= epsilon:
            points.append(point - normal * distance)
        next_index = (index + 1) % 3
        other_distance = distances[next_index]
        if (distance < -epsilon and other_distance > epsilon) or (distance > epsilon and other_distance < -epsilon):
            factor = distance / (distance - other_distance)
            points.append(point.lerp(triangle[next_index], factor))
    return points


def _triangle_intersection(first, second, normal_a, normal_b, epsilon):
    direction = normal_a.cross(normal_b)
    if direction.length_squared < 1.0e-12:
        # Coplanar overlap is an area, not a unique welding centerline.
        return None
    direction.normalize()
    cut_a = _triangle_plane_points(first, second[0], normal_b, epsilon)
    cut_b = _triangle_plane_points(second, first[0], normal_a, epsilon)
    if len(cut_a) < 2 or len(cut_b) < 2:
        return None
    origin = cut_a[0]
    values_a = [(point - origin).dot(direction) for point in cut_a]
    values_b = [(point - origin).dot(direction) for point in cut_b]
    start = max(min(values_a), min(values_b))
    end = min(max(values_a), max(values_b))
    if end - start <= epsilon:
        return None
    normal = _unit(normal_a + normal_b, normal_a)
    return origin + direction * start, origin + direction * end, normal, normal.copy()


def _near_feature_segments(source, target, threshold):
    """Use full boundary/sharp edges near a surface, never arbitrary far pairs.

    Checking both endpoints plus three interior samples excludes short spurs
    from long edges that merely end at a contact.  It also avoids triangulation
    diagonals across a broad near-coplanar patch.
    """
    result = []
    allowance = threshold + max(source.epsilon, target.epsilon)
    for first, second, edge_normal in source.feature_edges:
        begin = source.vertices[first]
        end = source.vertices[second]
        hits = []
        for factor in (0.0, 0.25, 0.5, 0.75, 1.0):
            point = begin.lerp(end, factor)
            location, normal, face_index, distance = target.bvh.find_nearest(point, allowance)
            if location is None or distance > allowance:
                hits = []
                break
            target_normal = target.normals[face_index] if face_index is not None else normal
            hits.append(((point + location) * 0.5, _unit(edge_normal + target_normal, edge_normal)))
        if hits:
            # Interior samples keep a projected edge on curved receiving faces.
            for index in range(len(hits) - 1):
                result.append((hits[index][0], hits[index + 1][0], hits[index][1], hits[index + 1][1]))
    return result


def _segments_kdtree(segments):
    tree = KDTree(len(segments) * 3)
    for index, (first, second, _normal_a, _normal_b) in enumerate(segments):
        tree.insert(first, index)
        tree.insert((first + second) * 0.5, index)
        tree.insert(second, index)
    tree.balance()
    return tree


def _point_segment_distance(point, begin, end):
    delta = end - begin
    denominator = delta.length_squared
    if denominator <= 1.0e-24:
        return (point - begin).length
    factor = max(0.0, min(1.0, (point - begin).dot(delta) / denominator))
    return (point - (begin + delta * factor)).length


def _segments_to_paths(segments, epsilon):
    buckets = defaultdict(list)
    positions = []
    normal_sums = []
    normal_fallbacks = []
    counts = []
    adjacency = defaultdict(set)

    def add_node(point, normal):
        key = tuple(math.floor(component / epsilon) for component in point)
        found = None
        best_distance = epsilon * epsilon
        for x in range(key[0] - 1, key[0] + 2):
            for y in range(key[1] - 1, key[1] + 2):
                for z in range(key[2] - 1, key[2] + 2):
                    for index in buckets.get((x, y, z), ()):
                        distance = (positions[index] / counts[index] - point).length_squared
                        if distance <= best_distance:
                            found, best_distance = index, distance
        if found is not None:
            positions[found] += point
            counts[found] += 1
            normal_sums[found] += normal
            return found
        index = len(positions)
        positions.append(point.copy())
        normal_sums.append(normal.copy())
        normal_fallbacks.append(normal.copy())
        counts.append(1)
        buckets[key].append(index)
        return index

    for first, second, normal_a, normal_b in segments:
        if (second - first).length <= epsilon:
            continue
        a = add_node(first, normal_a)
        b = add_node(second, normal_b)
        if a != b:
            adjacency[a].add(b)
            adjacency[b].add(a)
    points = [point / count for point, count in zip(positions, counts)]
    normals = [_unit(normal, fallback) for normal, fallback in zip(normal_sums, normal_fallbacks)]
    paths = []
    for chain, closed in _walk_graph(adjacency):
        if len(chain) >= (3 if closed else 2):
            path = WeldPath([points[index] for index in chain], [normals[index] for index in chain], closed)
            if path_length(path) > epsilon * 4.0:
                paths.append(path)
    return paths


def _smooth_path(path, amount):
    if amount <= 0.0 or len(path.points) < 3:
        return path
    amount = min(1.0, amount)
    points = [point.copy() for point in path.points]
    # A gentle Taubin pair limits shrinkage compared with repeated averaging.
    for factor in (0.5 * amount, -0.53 * amount):
        previous = points
        points = []
        for index, point in enumerate(previous):
            if not path.closed and index in (0, len(previous) - 1):
                points.append(point.copy())
            else:
                average = (previous[index - 1] + previous[(index + 1) % len(previous)]) * 0.5
                points.append(point + (average - point) * factor)
    return WeldPath(points, [normal.copy() for normal in path.normals], path.closed, path.label)


def extract_joint_paths(obj_a, obj_b, threshold=0.01, sample_count=96, smoothing=0.0):
    """Extract independent intersection curves or nearby feature-edge seams.

    Intersection segments retain their connectivity instead of being sorted as
    an unstructured point cloud.  Proximity is restricted to surface-boundary
    and sharp-feature edges actually inside ``threshold``.  Broad smooth
    contact without a unique seam should be specified with edges or a curve.
    """
    if obj_a is None or obj_b is None or obj_a.type != "MESH" or obj_b.type != "MESH":
        raise ValueError("Select two Mesh objects for a joint.")
    if obj_a == obj_b:
        raise ValueError("Choose two different Mesh objects.")
    threshold = float(threshold)
    smoothing = float(smoothing)
    if not math.isfinite(threshold) or threshold < 0.0:
        raise ValueError("Joint Distance must be zero or greater.")
    if not math.isfinite(smoothing):
        raise ValueError("Path smoothing must be a finite value.")
    depsgraph = bpy.context.evaluated_depsgraph_get()
    first = _surface_snapshot(obj_a, depsgraph)
    second = _surface_snapshot(obj_b, depsgraph)
    epsilon = max(first.epsilon, second.epsilon) * 3.0
    intersections = []
    for index_a, index_b in first.bvh.overlap(second.bvh):
        triangle_a = [first.vertices[index] for index in first.triangles[index_a]]
        triangle_b = [second.vertices[index] for index in second.triangles[index_b]]
        segment = _triangle_intersection(
            triangle_a, triangle_b, first.normals[index_a], second.normals[index_b], epsilon
        )
        if segment is not None:
            intersections.append(segment)
    near_segments = _near_feature_segments(first, second, threshold)
    near_segments.extend(_near_feature_segments(second, first, threshold))
    if intersections and near_segments:
        tree = _segments_kdtree(intersections)
        retained = []
        for segment in near_segments:
            middle = (segment[0] + segment[1]) * 0.5
            candidates = tree.find_n(middle, min(12, len(intersections) * 3))
            distance = min(_point_segment_distance(middle, intersections[index][0], intersections[index][1]) for _co, index, _distance in candidates)
            if distance > max(threshold * 1.25, epsilon * 8.0):
                retained.append(segment)
        near_segments = retained
    paths = _segments_to_paths(intersections + near_segments, epsilon)
    if not paths:
        raise ValueError(
            "No valid seam was found within Joint Distance. Move the surfaces closer, "
            "adjust Joint Distance, or use selected edges/a curve for this contact."
        )
    paths.sort(key=path_length, reverse=True)
    result = []
    for index, path in enumerate(paths):
        path.label = f"{obj_a.name} + {obj_b.name} / Seam {index + 1}"
        result.append(resample_path(_smooth_path(path, smoothing), sample_count))
    return result
