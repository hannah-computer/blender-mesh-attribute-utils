import bmesh
from bpy.types import (
    Mesh,
    Panel,
)
from bpy.props import (CollectionProperty, BoolProperty)
from .mesh_meta import AttributeProps, UpdatingAttributeProps, get_supported_attributes, fetch_attrs

def ctxHasSelection(context):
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

class EditAttributesPanel(Panel):
    """Creates an Edit Attributes panel in the sidebar under 'Item'"""
    bl_label = "Attributes"
    bl_idname = "OBJECT_PT_edit_attributes"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Item"

    @classmethod
    def poll(cls, context):
        if context.mode != "EDIT_MESH":
            return False
        if context.space_data.type != "VIEW_3D":
            return False
        if not isinstance(context.object.data, Mesh):
            return False
        return True

    def draw(self, context):
        if not EditAttributesPanel.poll(context): return # Shouldn't happen
        
        if not ctxHasSelection(context):
            row = self.layout.row()
            row.label(text="Nothing selected")
            return
        
        if context.window_manager.edit_attrib_needs_depsgraph_update:
            fetch_attrs(context, context.window_manager.attribute_props)
            context.window_manager.edit_attrib_needs_depsgraph_update = False
        
        r = self.layout.row()
        r.operator("mesh.show_attributes")
        r.operator("mesh.batch_set_attributes")
        
        attrs = get_supported_attributes(context.object.data)
        for prop in context.window_manager.attribute_props:
            attr = attrs[prop.name]
            r = self.layout.row()
            r.label(icon=attr.domain_meta.icon, text="")
            r.prop(prop, attr.type_meta.field_name, text=prop.name)

CLASSES = [
    EditAttributesPanel,
]

PROPS = [
    # Store a WM property (not saved in blend file), which contains the editable UI properties
    # When changed by the user, these trigger a batch set operation (because they're UpdatingAttributeProps)
    ('attribute_props', CollectionProperty(type=UpdatingAttributeProps, options={"HIDDEN"})),
    ('edit_attrib_needs_depsgraph_update', BoolProperty(default=True, options={"HIDDEN"}))
]

