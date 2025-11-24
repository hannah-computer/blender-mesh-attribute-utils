import bpy
from bpy.types import Context

from . import (
    batch_set_attributes_op,
    show_attributes_op,
    rename_attribute_op,
    attribute_schema_op,
    edit_attributes_panel,
    mesh_meta,
)

bl_info = {
    "name": "Mesh Attribute Utils",
    "blender": (3, 4, 5),
    "category": "Mesh",
}

_CLASSES = (
    mesh_meta.CLASSES
    + batch_set_attributes_op.CLASSES
    + show_attributes_op.CLASSES
    + rename_attribute_op.CLASSES
    + attribute_schema_op.CLASSES
    + edit_attributes_panel.CLASSES
)
_PROPS = (
    edit_attributes_panel.PROPS
)

def _edit_mesh_menu_func(self, _context: Context):
    self.layout.operator(
        batch_set_attributes_op.BatchSetAttributesOp.bl_idname,
        icon="SPREADSHEET",
    )
    self.layout.operator(
        show_attributes_op.ShowAttributesOp.bl_idname,
        icon="SPREADSHEET",
    )

def _object_menu_func(self, _context: Context):
    self.layout.operator(
        rename_attribute_op.RenameAttributeOp.bl_idname,
        icon="SPREADSHEET",
    )
    self.layout.operator(
        attribute_schema_op.AttributeSchemaOp.bl_idname,
        icon="SPREADSHEET",
    )

@bpy.app.handlers.persistent
def _depsgraph_update_func(_1, _2):
    bpy.context.window_manager.edit_attrib_needs_depsgraph_update = True

def register() -> None:
    for clazz in _CLASSES:
        bpy.utils.register_class(clazz)
    for (prop_name, prop_value) in _PROPS:
        setattr(bpy.types.WindowManager, prop_name, prop_value)
    bpy.types.VIEW3D_MT_edit_mesh.append(_edit_mesh_menu_func)
    bpy.types.VIEW3D_MT_object.append(_object_menu_func)
    bpy.app.handlers.depsgraph_update_post.append(_depsgraph_update_func)

def unregister() -> None:
    for clazz in _CLASSES:
        bpy.utils.unregister_class(clazz)
    for (prop_name, _) in _PROPS:
        delattr(bpy.types.WindowManager, prop_name)
    bpy.types.VIEW3D_MT_edit_mesh.remove(_edit_mesh_menu_func)
    bpy.types.VIEW3D_MT_object.remove(_object_menu_func)
    bpy.app.handlers.depsgraph_update_post.remove(_depsgraph_update_func)
