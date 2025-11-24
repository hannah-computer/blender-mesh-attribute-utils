from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Tuple

import bmesh
import bpy
import collections
from bmesh.types import (
    BMEdge,
    BMEdgeSeq,
    BMFace,
    BMFaceSeq,
    BMLayerAccessEdge,
    BMLayerAccessFace,
    BMLayerAccessVert,
    BMLayerCollection,
    BMLayerItem,
    BMVert,
    BMVertSeq,
    BMesh,
)
from bpy.props import (
    BoolProperty,
    CollectionProperty,
    FloatProperty,
    FloatVectorProperty,
    IntProperty,
    StringProperty,
)
from bpy.types import Attribute, Context, Mesh, Operator
from mathutils import Vector


@dataclass
class DomainMeta:
    mode: str
    sel: Callable[[Mesh], int]
    mesh: Callable[[BMesh], (BMFaceSeq | BMEdgeSeq | BMVertSeq)]
    icon: str
    pos: Callable[[BMFace | BMEdge | BMVert], Vector]


DOMAIN_META = {
    "FACE": DomainMeta(
        mode="FACE",
        sel=lambda em: em.total_face_sel,
        mesh=lambda bm: bm.faces,
        icon="FACESEL",
        pos=lambda f: f.calc_center_median(),
    ),
    "EDGE": DomainMeta(
        mode="EDGE",
        sel=lambda em: em.total_edge_sel,
        mesh=lambda bm: bm.edges,
        icon="EDGESEL",
        pos=lambda e: e.verts[0].co.lerp(e.verts[1].co, 0.5),
    ),
    "POINT": DomainMeta(
        mode="VERT",
        sel=lambda em: em.total_vert_sel,
        mesh=lambda bm: bm.verts,
        icon="VERTEXSEL",
        pos=lambda v: v.co,
    ),
    # CORNER -- accessible via BMLoop but not selectable
    # not supported (inaccessible in bmesh): CURVE, INSTANCE, LAYER
}


@dataclass
class TypeMeta:
    collection: Callable[[BMFaceSeq | BMEdgeSeq | BMVertSeq], BMLayerCollection]
    field_name: str
    to_prop: Callable[[Any], Any] = lambda x: x
    from_prop: Callable[[Any], Any] = lambda x: x
    to_display: Callable[[Any], str] = lambda x: str(x)


TYPE_META = {
    "FLOAT": TypeMeta(
        collection=lambda d: d.layers.float,
        field_name="float_value",
        to_display=lambda x: f"{x:.2f}",
    ),
    "FLOAT_VECTOR": TypeMeta(
        collection=lambda d: d.layers.float_vector,
        field_name="float3_value",
        to_prop=lambda x: x.to_tuple(),
        to_display=lambda x: f"({x[0]:.2f}, {x[1]:.2f}, {x[2]:.2f})",
    ),
    "FLOAT_COLOR": TypeMeta(
        collection=lambda d: d.layers.float_color,
        field_name="color_value",
        to_prop=lambda x: x.to_tuple(),
        to_display=lambda x: f"({x[0]:.2f}, {x[1]:.2f}, {x[2]:.2f}, {x[3]:.2f})",
    ),
    "BYTE_COLOR": TypeMeta(
        collection=lambda d: d.layers.color,
        field_name="color_value",
        to_prop=lambda x: x.to_tuple(),
        to_display=lambda x: f"#{int(x[0]*255):02x}{int(x[1]*255):02x}{int(x[2]*255):02x}{int(x[3]*255):02x}",
    ),
    "INT": TypeMeta(
        collection=lambda d: d.layers.int,
        field_name="int_value",
    ),
    "BOOLEAN": TypeMeta(
        collection=lambda d: d.layers.bool,
        field_name="bool_value",
    ),
    "STRING": TypeMeta(
        collection=lambda d: d.layers.string,
        field_name="string_value",
        to_prop=lambda x: x.decode(),
        from_prop=lambda x: x.encode(),
        to_display=lambda x: x.decode(),
    ),
    # inaccessible in bmesh layers: FLOAT2, QUATERNION, FLOAT4X4, INT8, INT32_2D
}

# Attribute props for the batch UI
class AttributeProps(bpy.types.PropertyGroup):
    name: StringProperty(name="name")
    write: BoolProperty(name="write")

    float_value: FloatProperty(name="float_value")
    float3_value: FloatVectorProperty(name="float3_value", size=3)
    color_value: FloatVectorProperty(name="color_value", size=4, subtype="COLOR")
    int_value: IntProperty(name="int_value")
    bool_value: BoolProperty(name="bool_value")
    string_value: StringProperty(name="string_value")

# This attribute class is used in the edit panel
# Updates to these attribute props trigger a global update from the props stored in the window manager
def do_update_from_panel(self, ctx):
    for prop in ctx.window_manager.attribute_props:
        prop.write = prop == self # Write only to the props being updated
    bpy.ops.mesh.batch_set_attributes(do_override_to_wm = True)
class UpdatingAttributeProps(AttributeProps):
    name: StringProperty(name="name")
    write: BoolProperty(name="write")

    float_value: FloatProperty(name="float_value", update=do_update_from_panel)
    float3_value: FloatVectorProperty(name="float3_value", size=3, update=do_update_from_panel)
    color_value: FloatVectorProperty(name="color_value", size=4, subtype="COLOR", update=do_update_from_panel)
    int_value: IntProperty(name="int_value", update=do_update_from_panel)
    bool_value: BoolProperty(name="bool_value", update=do_update_from_panel)
    string_value: StringProperty(name="string_value", update=do_update_from_panel)


@dataclass
class AttributeMeta:
    name: str
    domain_meta: DomainMeta
    type_meta: TypeMeta

    def get_layer(
        self, b_mesh: BMesh
    ) -> Tuple[BMFaceSeq | BMEdgeSeq | BMVertSeq, BMLayerItem]:
        domain = self.domain_meta.mesh(b_mesh)
        collection = self.type_meta.collection(domain)
        layer: BMLayerItem = collection[self.name]
        return domain, layer


def get_supported_attributes(mesh: Mesh, selection=True) -> dict[str, AttributeMeta]:
    attrs = {}
    for attr in mesh.attributes.values():
        if attr.is_internal:
            continue
        domain_meta = DOMAIN_META.get(attr.domain)
        if domain_meta is None:
            continue
        if selection and domain_meta.sel(mesh) == 0:
            continue
        type_meta = TYPE_META.get(attr.data_type)
        if type_meta is None:
            continue
        attrs[attr.name] = AttributeMeta(attr.name, domain_meta, type_meta)
    return attrs

def fetch_attrs(context: Context, props: CollectionProperty(type=AttributeProps, options={"HIDDEN"})):
    o_mesh = context.object.data
    b_mesh = bmesh.from_edit_mesh(o_mesh)
    props.clear()

    for attr in get_supported_attributes(o_mesh).values():
        if attr.domain_meta.mode not in b_mesh.select_mode:
            continue
        domain, layer = attr.get_layer(b_mesh)
        values = collections.Counter()
        for element in domain:
            if element.select:
                value = element[layer]
                values[attr.type_meta.to_prop(value)] += 1

        prop = props.add()
        prop.name = attr.name
        prop.write = len(values) == 1
        value = values.most_common(1)[0][0]
        prop[attr.type_meta.field_name] = value

CLASSES = [
    AttributeProps,
    UpdatingAttributeProps,
]

