from dataclasses import dataclass

import blf
import bmesh
import bpy
import mathutils
from bpy.props import BoolProperty
from bpy.types import (
    Context,
    GizmoGroup,
    Mesh,
    Operator,
    Panel,
    RegionView3D,
    SpaceView3D,
)
from bpy.app.handlers import depsgraph_update_post
from bpy_extras import view3d_utils
from mathutils import Vector

from .mesh_meta import DOMAIN_META, TYPE_META

_FONT = 0
_MAX_ITEMS = 100  # don't go mad with large meshes


@dataclass
class _AttributeValue:
    pos: Vector
    value: str

class ShowAttributesOp(Operator):
    bl_idname = "mesh.show_attributes"
    bl_label = "Show Attributes"
    bl_description = "Show the values of the current mesh attribute in the 3D view"
    bl_options = {"REGISTER"}

    _handle: object
    _data: list[_AttributeValue]
    _attribute_index: int
    _initial_mesh: Mesh
    _initial_show_extra_indices: bool

    def _start_hook(self, context):
        self._stop_hook()
        self._handle = SpaceView3D.draw_handler_add(
            self._draw_handler, (context,), "WINDOW", "POST_PIXEL"
        )
        depsgraph_update_post.append(self._depsgraph_hook)

    def _stop_hook(self):
        if self._depsgraph_hook in depsgraph_update_post:
            depsgraph_update_post.remove(self._depsgraph_hook)
        if not self._handle is None:
            bpy.types.SpaceView3D.draw_handler_remove(self._handle, "WINDOW")
            self._handle = None
    
    def _depsgraph_hook(self, _1, _2):
        self._attribute_index = -1 # Force update; View is already redrawing

    @classmethod
    def poll(cls, context):
        if context.mode != "EDIT_MESH":
            return False
        if context.space_data.type != "VIEW_3D":
            return False
        if not isinstance(context.object.data, Mesh):
            return False
        return True

    def _refresh_data(self, context: Context) -> bool:
        o_mesh = context.object.data
        if o_mesh.attributes.active_index == self._attribute_index:
            return True
        self._data = []
        self._attribute_index = o_mesh.attributes.active_index
        attr = o_mesh.attributes.active
        name = attr.name
        domain_name = attr.domain
        type_name = attr.data_type
        if attr.is_internal:
            context.area.header_text_set(f"Not showing {name}: internal")
            return False
        domain_meta = DOMAIN_META.get(domain_name)
        if domain_meta is None:
            context.area.header_text_set(
                f"Not showing {name}: domain {domain_name} is not supported"
            )
            return False
        type_meta = TYPE_META.get(type_name)
        if type_meta is None:
            context.area.header_text_set(
                f"Not showing {name}: type {type_name} is not supported"
            )
            return False

        b_mesh = bmesh.from_edit_mesh(o_mesh)
        domain = domain_meta.mesh(b_mesh)
        collection = type_meta.collection(domain)
        layer = collection[name]

        for element in domain[:_MAX_ITEMS]:
            value = type_meta.to_display(element[layer])
            self._data.append(
                _AttributeValue(
                    pos=domain_meta.pos(element),
                    value=value,
                )
            )
        context.area.header_text_set(f"Showing {name}")
        return True

    def _draw_handler(self, context: Context):
        if not ShowAttributesOp.poll(context):
            return # Don't crash if the user leaves edit mode
        obj = context.edit_object
        if not self._data:
            return
        blf.size(
            _FONT,
            context.preferences.ui_styles[0].widget.points
            * context.preferences.system.ui_scale,
        )
        color = context.preferences.themes[0].view_3d.space.text_hi
        blf.color(_FONT, color.r, color.g, color.b, 1)
        blf.enable(_FONT, blf.SHADOW)

        for item in self._data:
            screen_pos = view3d_utils.location_3d_to_region_2d(
                context.region,
                context.space_data.region_3d,
                obj.matrix_world @ item.pos,
            )
            if screen_pos is None:
                continue
            dx, dy = blf.dimensions(_FONT, item.value)
            blf.position(_FONT, screen_pos.x - dx / 2, screen_pos.y - dy / 2, 0)
            blf.draw(_FONT, item.value)

    def invoke(self, context: Context, event):
        self._handle = None
        self._attribute_index = -1
        self._data = []
        self._initial_mesh = context.object.data
        # Interferes with the text we're showing
        self._initial_show_extra_indices = context.space_data.overlay.show_extra_indices
        context.space_data.overlay.show_extra_indices = False
        self._refresh_data(context)
        self._start_hook(context)
        context.window_manager.modal_handler_add(self)
        return {"RUNNING_MODAL"}

    def modal(self, context: Context, event):
        if not ShowAttributesOp.poll(context):
            self._stop_hook()
            return {"CANCELLED"}
        context.area.tag_redraw()
        if (
            event.type in {"RIGHTMOUSE", "ESC"}
            or context.object.data != self._initial_mesh
        ):
            context.area.header_text_set(None)
            context.space_data.overlay.show_extra_indices = (
                self._initial_show_extra_indices
            )
            self._stop_hook()
            return {"CANCELLED"}
        self._refresh_data(context)
        return {"PASS_THROUGH"}


CLASSES = [
    ShowAttributesOp,
]
