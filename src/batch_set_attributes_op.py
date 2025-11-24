import collections

import bmesh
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
from bpy.props import (CollectionProperty, BoolProperty)
from bpy.types import Attribute, Context, Mesh, Operator
from mathutils import Vector

from .mesh_meta import AttributeProps, get_supported_attributes, fetch_attrs


class BatchSetAttributesOp(Operator):
    """Set multiple attributes in batch."""

    bl_idname = "mesh.batch_set_attributes"
    bl_label = "Batch Set Attributes"
    bl_description = "Set attributes for the selected vertexes, edges and/or faces."
    bl_options = {"REGISTER", "UNDO_GROUPED"}

    props: CollectionProperty(type=AttributeProps, options={"HIDDEN"})
    do_override_to_wm: BoolProperty(default=False, options={"HIDDEN"})

    @classmethod
    def poll(cls, context: Context):
        if context.mode != "EDIT_MESH":
            return False
        mesh = context.object.data
        if not isinstance(mesh, Mesh):
            return False
        bm = None
        for attr in get_supported_attributes(mesh).values():
            if bm is None:
                bm = bmesh.from_edit_mesh(mesh)
            if attr.domain_meta.mode in bm.select_mode:
                return True
        return False

    def invoke(self, context: Context, event):
        fetch_attrs(context, self.props)
        return context.window_manager.invoke_props_dialog(self)

    def draw(self, context):
        self.layout.label(text="Only checked attributes are written.")
        attrs = get_supported_attributes(context.object.data)
        for prop in self.props:
            attr = attrs[prop.name]
            r = self.layout.row()
            r.prop(prop, "write", text="")
            r.label(icon=attr.domain_meta.icon, text="")
            r.prop(prop, attr.type_meta.field_name, text=prop.name)

    def execute(self, context):
        # I can't seem to pass the list in directly when triggering the operator
        # (I get TypeError: Converting py args to operator properties: MESH_OT_batch_set_attributes.props expected a each sequence member to be a dict for an RNA collection, not UpdatingAttributeProps)
        # So, I pass a boolean in to override the source of the props list from local to window prop
        # Hacky, but I don't see a way around it
        props = context.window_manager.attribute_props if self.do_override_to_wm else self.props
        
        report = []
        b_mesh = bmesh.from_edit_mesh(context.object.data)
        attrs = get_supported_attributes(context.object.data)
        for prop in props:
            if not prop.write:
                continue
            attr = attrs[prop.name]
            domain, layer = attr.get_layer(b_mesh)
            value = attr.type_meta.from_prop(prop[attr.type_meta.field_name])
            changed = 0
            for element in domain:
                if element.select:
                    prev = element[layer]
                    if prev != value:
                        changed += 1
                        element[layer] = value
            if changed != 0:
                report.append(f"{attr.name} on {changed}")
        if not report:
            self.report({"OPERATOR"}, "No attributes changed")
            return {"CANCELLED"}
        bmesh.update_edit_mesh(context.object.data)
        self.report({"OPERATOR"}, f"set {', '.join(report)} elements")
        return {"FINISHED"}


CLASSES = [
    BatchSetAttributesOp,
]
