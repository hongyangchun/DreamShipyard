"""
Reusable Blender mesh and collection utilities for DreamShipyard.
All helper inputs accept meters unless explicitly suffixed with `_mm`.
"""
from __future__ import annotations

import math
from typing import Sequence

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector


def ensure_collection(name: str, parent: bpy.types.Collection | None = None) -> bpy.types.Collection:
    """Return an existing collection by name or create and link a new one."""
    if name in bpy.data.collections:
        col = bpy.data.collections[name]
    else:
        col = bpy.data.collections.new(name)
        target = parent if parent is not None else bpy.context.scene.collection
        target.children.link(col)
    return col


def link_object(obj: bpy.types.Object, collection: bpy.types.Collection) -> bpy.types.Object:
    """Ensure `obj` is linked exclusively to `collection`."""
    for col in list(obj.users_collection):
        col.objects.unlink(obj)
    collection.objects.link(obj)
    return obj


def set_smooth(mesh: bpy.types.Mesh, smooth: bool = True) -> None:
    """Apply smooth or flat shading across all polygons of a mesh."""
    if len(mesh.polygons) > 0:
        mesh.polygons.foreach_set("use_smooth", [smooth] * len(mesh.polygons))


def assign_material(obj: bpy.types.Object, material: bpy.types.Material | None) -> None:
    """Assign `material` to slot 0 of `obj.data` if provided."""
    if material is None:
        return
    if len(obj.data.materials) == 0:
        obj.data.materials.append(material)
    else:
        obj.data.materials[0] = material


def create_mesh_object(
    name: str,
    verts: Sequence[tuple[float, float, float]],
    faces: Sequence[Sequence[int]],
    collection: bpy.types.Collection,
    material: bpy.types.Material | None = None,
    smooth: bool = True,
    recalc_normals: bool = True,
) -> bpy.types.Object:
    """Create a mesh object from raw vertices and face index lists."""
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(list(verts), [], [list(f) for f in faces])
    if recalc_normals:
        bm = bmesh.new()
        bm.from_mesh(mesh)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.to_mesh(mesh)
        bm.free()
    set_smooth(mesh, smooth)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    link_object(obj, collection)
    assign_material(obj, material)
    return obj


def _orthonormal_frame(tangent: Vector) -> tuple[Vector, Vector]:
    """Compute a stable pair of unit vectors perpendicular to `tangent`."""
    t = tangent.normalized()
    ref = Vector((0.0, 0.0, 1.0)) if abs(t.z) < 0.92 else Vector((1.0, 0.0, 0.0))
    u = t.cross(ref).normalized()
    v = t.cross(u).normalized()
    return (u, v)


def append_tapered_cylinder_bm(
    bm: bmesh.types.BMesh,
    p0: Vector,
    p1: Vector,
    r0: float,
    r1: float,
    segments: int = 16,
    cap_ends: bool = True,
) -> None:
    """Append a tapered cylinder from `p0` (radius `r0`) to `p1` (radius `r1`) into `bm`."""
    axis = p1 - p0
    if axis.length < 1e-7:
        return
    u, v = _orthonormal_frame(axis)
    ring0 = []
    ring1 = []
    for i in range(segments):
        ang = (2.0 * math.pi * i) / segments
        ca, sa = math.cos(ang), math.sin(ang)
        n = u * ca + v * sa
        ring0.append(bm.verts.new(p0 + n * r0))
        ring1.append(bm.verts.new(p1 + n * r1))

    for i in range(segments):
        j = (i + 1) % segments
        bm.faces.new((ring0[i], ring0[j], ring1[j], ring1[i]))
    if cap_ends:
        bm.faces.new(list(reversed(ring0)))
        bm.faces.new(ring1)


def create_tapered_cylinder(
    name: str,
    p0_m: tuple[float, float, float],
    p1_m: tuple[float, float, float],
    r0_m: float,
    r1_m: float,
    collection: bpy.types.Collection,
    material: bpy.types.Material | None = None,
    segments: int = 16,
    smooth: bool = True,
) -> bpy.types.Object:
    """Create a standalone tapered cylinder object between two 3D points (meters)."""
    bm = bmesh.new()
    append_tapered_cylinder_bm(bm, Vector(p0_m), Vector(p1_m), r0_m, r1_m, segments=segments)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    set_smooth(mesh, smooth)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    link_object(obj, collection)
    assign_material(obj, material)
    return obj


def append_box_bm(
    bm: bmesh.types.BMesh,
    center_m: tuple[float, float, float],
    size_m: tuple[float, float, float],
    rot_euler: tuple[float, float, float] = (0.0, 0.0, 0.0),
) -> None:
    """Append an oriented rectangular box into `bm`."""
    mat = (
        Matrix.Translation(Vector(center_m))
        @ Euler(rot_euler, "XYZ").to_matrix().to_4x4()
        @ Matrix.Diagonal((size_m[0], size_m[1], size_m[2], 1.0))
    )
    bmesh.ops.create_cube(bm, size=1.0, matrix=mat)


def append_tube_along_points_bm(
    bm: bmesh.types.BMesh,
    points_m: Sequence[tuple[float, float, float]],
    radius_start_m: float,
    radius_end_m: float | None = None,
    segments: int = 10,
    cap_ends: bool = True,
) -> None:
    """Sweep a circular cross-section along a 3D polyline into `bm`."""
    n_pts = len(points_m)
    if n_pts < 2:
        return
    r_end = radius_start_m if radius_end_m is None else radius_end_m
    vecs = [Vector(p) for p in points_m]

    rings: list[list[bmesh.types.BMVert]] = []
    prev_u: Vector | None = None
    for idx, pt in enumerate(vecs):
        if idx == 0:
            tan = vecs[1] - vecs[0]
        elif idx == n_pts - 1:
            tan = vecs[-1] - vecs[-2]
        else:
            tan = vecs[idx + 1] - vecs[idx - 1]
        if tan.length < 1e-7:
            tan = Vector((1.0, 0.0, 0.0))
        tan.normalize()
        if prev_u is None:
            u, v = _orthonormal_frame(tan)
        else:
            # Parallel transport to prevent twist along curved rails
            u = prev_u - tan * prev_u.dot(tan)
            if u.length < 1e-6:
                u, v = _orthonormal_frame(tan)
            else:
                u.normalize()
                v = tan.cross(u).normalized()
        prev_u = u
        t = idx / (n_pts - 1)
        rad = radius_start_m + (r_end - radius_start_m) * t
        ring = []
        for s in range(segments):
            ang = (2.0 * math.pi * s) / segments
            offset = (u * math.cos(ang) + v * math.sin(ang)) * rad
            ring.append(bm.verts.new(pt + offset))
        rings.append(ring)

    for idx in range(n_pts - 1):
        r0, r1 = rings[idx], rings[idx + 1]
        for s in range(segments):
            sn = (s + 1) % segments
            bm.faces.new((r0[s], r0[sn], r1[sn], r1[s]))
    if cap_ends:
        bm.faces.new(list(reversed(rings[0])))
        bm.faces.new(rings[-1])


def finish_bmesh_object(
    bm: bmesh.types.BMesh,
    name: str,
    collection: bpy.types.Collection,
    material: bpy.types.Material | None = None,
    smooth: bool = True,
) -> bpy.types.Object:
    """Finalize `bm` into a linked Blender object and free the bmesh."""
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    set_smooth(mesh, smooth)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    link_object(obj, collection)
    assign_material(obj, material)
    return obj
