# SPDX-License-Identifier: GPL-3.0-or-later
"""Small data API adapters for Blender 2.82 through the 5.x series.

Added by the PadeeL-WeldForge compatibility update, 2026-12-29. Prefer feature
detection so bug-fix releases do not need separate code paths.
"""


def iter_child_collections(collection):
    """Traverse nested collections without relying on children_recursive.

    A collection may have several parents. The visited set avoids processing
    the same collection twice when it occurs in more than one branch.
    """
    pending = list(collection.children)
    seen = set()
    while pending:
        child = pending.pop()
        key = child.as_pointer()
        if key in seen:
            continue
        seen.add(key)
        yield child
        pending.extend(child.children)


def mesh_corner_normal(mesh, loop_index, vertex_index):
    """Read modern corner normals or the legacy split-loop normal.

    The caller calculates split normals on versions that expose that method.
    Reading vertex normals alone loses authored sharp/custom split normals.
    """
    corner_normals = getattr(mesh, "corner_normals", None)
    if corner_normals is not None and len(corner_normals) > loop_index:
        return corner_normals[loop_index].vector.copy()
    loop = mesh.loops[loop_index]
    normal = getattr(loop, "normal", None)
    if normal is not None:
        return normal.copy()
    return mesh.vertices[vertex_index].normal.copy()
