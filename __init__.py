# SPDX-License-Identifier: GPL-3.0-or-later
bl_info = {
    "name": "Set Driven Key (Maya-style)",
    "author": "ChatGPTBlender Bob",
    "version": (1, 13),
    "blender": (4, 0, 0),
    "location": "3D View > N Panel > Animation Tab",
    "description": "Maya-like Set Driven Key system with per-driven locks, prev/next key nav, and 9 labeled highlight buttons",
    "category": "Animation",
}

import bpy

# ------------------------------------------------
# Helpers
# ------------------------------------------------
def get_driver_properties(obj):
    """Return built-in + custom properties for driver"""
    if not obj:
        return []
    props = [
        ("location.x", "Translate X", ""),
        ("location.y", "Translate Y", ""),
        ("location.z", "Translate Z", ""),
        ("rotation_euler.x", "Rotate X", ""),
        ("rotation_euler.y", "Rotate Y", ""),
        ("rotation_euler.z", "Rotate Z", ""),
        ("scale.x", "Scale X", ""),
        ("scale.y", "Scale Y", ""),
        ("scale.z", "Scale Z", ""),
    ]
    for key in obj.keys():
        if key not in "_RNA_UI":
            props.append((f'["{key}"]', f'Custom: {key}', ""))
    return props

def has_trs_drivers(obj):
    """Check if object has any driver among location/rotation_euler/scale xyz"""
    if not obj or not obj.animation_data:
        return False
    for fcu in obj.animation_data.drivers:
        if fcu.data_path in {"location", "rotation_euler", "scale"} and fcu.array_index in {0,1,2}:
            return True
    return False

def set_trs_driver_mute(obj, mute: bool):
    """Mute/unmute TRS driver FCurves so user can pose when unlocked."""
    if not obj or not obj.animation_data:
        return
    for fcu in obj.animation_data.drivers:
        if fcu.data_path in {"location", "rotation_euler", "scale"} and fcu.array_index in {0,1,2}:
            try:
                fcu.mute = mute
            except Exception:
                pass

def get_sorted_driver_values_from_stored_keys(props, obj_name):
    """Collect unique driver values from stored snapshots for a specific driven object."""
    vals = set()
    for k in props.keys:
        for dv in k.driven_values:
            if dv.name.startswith(obj_name + "|"):
                vals.add(float(k.driver_value))
                break  # one hit per snapshot is enough
    return sorted(vals)

def get_sorted_driver_values_from_fcurves(obj):
    """Collect unique driver values (x of FCurve points) from TRS driver FCurves."""
    vals = set()
    if obj and obj.animation_data:
        for fcu in obj.animation_data.drivers:
            if fcu.data_path in {"location", "rotation_euler", "scale"} and fcu.array_index in {0,1,2}:
                for kp in fcu.keyframe_points:
                    vals.add(float(kp.co[0]))
    return sorted(vals)

def get_current_driver_value(driver_obj, driver_prop):
    """Read current driver prop numeric value."""
    if driver_prop.startswith("location."):
        axis = driver_prop.split(".")[1]; idx = {"x":0,"y":1,"z":2}[axis]
        return float(driver_obj.location[idx])
    if driver_prop.startswith("rotation_euler."):
        axis = driver_prop.split(".")[1]; idx = {"x":0,"y":1,"z":2}[axis]
        return float(driver_obj.rotation_euler[idx])
    if driver_prop.startswith("scale."):
        axis = driver_prop.split(".")[1]; idx = {"x":0,"y":1,"z":2}[axis]
        return float(driver_obj.scale[idx])
    if driver_prop.startswith('["'):
        key = driver_prop[2:].split('"]')[0]
        return float(driver_obj.get(key, 0.0))
    # fallback
    try:
        return float(driver_obj.path_resolve(driver_prop))
    except Exception:
        return 0.0

def set_driver_value(driver_obj, driver_prop, value: float):
    """Set driver property to value (supports TRS + custom props)."""
    if driver_prop.startswith("location."):
        axis = driver_prop.split(".")[1]; idx = {"x":0,"y":1,"z":2}[axis]
        v = list(driver_obj.location); v[idx] = value; driver_obj.location = v
        return
    if driver_prop.startswith("rotation_euler."):
        axis = driver_prop.split(".")[1]; idx = {"x":0,"y":1,"z":2}[axis]
        v = list(driver_obj.rotation_euler); v[idx] = value; driver_obj.rotation_euler = v
        return
    if driver_prop.startswith("scale."):
        axis = driver_prop.split(".")[1]; idx = {"x":0,"y":1,"z":2}[axis]
        v = list(driver_obj.scale); v[idx] = value; driver_obj.scale = v
        return
    if driver_prop.startswith('["'):
        key = driver_prop[2:].split('"]')[0]
        driver_obj[key] = value
        return
    # fallback best-effort
    try:
        # path_resolve is read-mostly; when it returns a Python float, you can't set it directly.
        # Add more explicit cases above if you need other data_paths.
        setattr(driver_obj, driver_prop, value)
    except Exception:
        pass

# ------------------------------------------------
# Data structures
# ------------------------------------------------
class SDKDriven(bpy.types.PropertyGroup):
    name: bpy.props.StringProperty()
    enabled: bpy.props.BoolProperty(name="Enabled", default=True)
    locked: bpy.props.BoolProperty(name="Locked", default=False)  # UI lock state

class SDKDrivenValue(bpy.types.PropertyGroup):
    name: bpy.props.StringProperty()
    value: bpy.props.FloatProperty()

class SDKKeyframe(bpy.types.PropertyGroup):
    driver_value: bpy.props.FloatProperty()
    driven_values: bpy.props.CollectionProperty(type=SDKDrivenValue)

class SDKProperties(bpy.types.PropertyGroup):
    driver_obj: bpy.props.PointerProperty(name="Driver Object", type=bpy.types.Object)
    driver_prop: bpy.props.EnumProperty(
        name="Driver Property",
        items=lambda self, context: get_driver_properties(self.driver_obj),
    )
    driven_objs: bpy.props.CollectionProperty(type=SDKDriven)
    keys: bpy.props.CollectionProperty(type=SDKKeyframe)

    # Shared highlight toggles (9 buttons)
    use_tx: bpy.props.BoolProperty(name="Tx", default=False)
    use_ty: bpy.props.BoolProperty(name="Ty", default=False)
    use_tz: bpy.props.BoolProperty(name="Tz", default=False)
    use_rx: bpy.props.BoolProperty(name="Rx", default=False)
    use_ry: bpy.props.BoolProperty(name="Ry", default=False)
    use_rz: bpy.props.BoolProperty(name="Rz", default=False)
    use_sx: bpy.props.BoolProperty(name="Sx", default=False)
    use_sy: bpy.props.BoolProperty(name="Sy", default=False)
    use_sz: bpy.props.BoolProperty(name="Sz", default=False)

# ------------------------------------------------
# Operators
# ------------------------------------------------
class SDK_OT_AddDrivenObj(bpy.types.Operator):
    bl_idname = "sdk.add_driven_obj"
    bl_label = "Add Driven Object(s)"

    def execute(self, context):
        props = context.scene.sdk_props
        props.driven_objs.clear()
        for obj in context.selected_objects:
            item = props.driven_objs.add()
            item.name = obj.name
            item.enabled = True
            item.locked = has_trs_drivers(obj)
        return {'FINISHED'}

class SDK_OT_PrevKeyEntry(bpy.types.Operator):
    """Jump the driver to the previous keyed driver value relevant to this driven object."""
    bl_idname = "sdk.prev_key_entry"
    bl_label = "Previous Key"

    item_index: bpy.props.IntProperty()

    def execute(self, context):
        props = context.scene.sdk_props
        i = self.item_index
        if i < 0 or i >= len(props.driven_objs):
            self.report({'WARNING'}, "Invalid driven entry")
            return {'CANCELLED'}

        entry = props.driven_objs[i]
        obj = bpy.data.objects.get(entry.name)
        if not obj:
            self.report({'WARNING'}, f"Object not found: {entry.name}")
            return {'CANCELLED'}

        # Gather driver X values
        drv_vals = get_sorted_driver_values_from_stored_keys(props, entry.name)
        if not drv_vals:
            drv_vals = get_sorted_driver_values_from_fcurves(obj)

        if not drv_vals:
            self.report({'INFO'}, "No keys found for this driven")
            return {'CANCELLED'}

        cur = get_current_driver_value(props.driver_obj, props.driver_prop)
        EPS = 1e-6
        prev_vals = [v for v in drv_vals if v < cur - EPS]
        if not prev_vals:
            self.report({'INFO'}, "No previous key")
            return {'CANCELLED'}

        set_driver_value(props.driver_obj, props.driver_prop, prev_vals[-1])
        return {'FINISHED'}

class SDK_OT_NextKeyEntry(bpy.types.Operator):
    """Jump the driver to the next keyed driver value relevant to this driven object."""
    bl_idname = "sdk.next_key_entry"
    bl_label = "Next Key"

    item_index: bpy.props.IntProperty()

    def execute(self, context):
        props = context.scene.sdk_props
        i = self.item_index
        if i < 0 or i >= len(props.driven_objs):
            self.report({'WARNING'}, "Invalid driven entry")
            return {'CANCELLED'}

        entry = props.driven_objs[i]
        obj = bpy.data.objects.get(entry.name)
        if not obj:
            self.report({'WARNING'}, f"Object not found: {entry.name}")
            return {'CANCELLED'}

        # Gather driver X values
        drv_vals = get_sorted_driver_values_from_stored_keys(props, entry.name)
        if not drv_vals:
            drv_vals = get_sorted_driver_values_from_fcurves(obj)

        if not drv_vals:
            self.report({'INFO'}, "No keys found for this driven")
            return {'CANCELLED'}

        cur = get_current_driver_value(props.driver_obj, props.driver_prop)
        EPS = 1e-6
        next_vals = [v for v in drv_vals if v > cur + EPS]
        if not next_vals:
            self.report({'INFO'}, "No next key")
            return {'CANCELLED'}

        set_driver_value(props.driver_obj, props.driver_prop, next_vals[0])
        return {'FINISHED'}

class SDK_OT_ToggleLockEntry(bpy.types.Operator):
    """Toggle lock state for one driven object.
    Locked: drivers active (unmuted). Unlocked: drivers muted to allow posing."""
    bl_idname = "sdk.toggle_lock_entry"
    bl_label = "Toggle Lock (Entry)"

    item_index: bpy.props.IntProperty()

    def execute(self, context):
        props = context.scene.sdk_props
        i = self.item_index
        if i < 0 or i >= len(props.driven_objs):
            self.report({'WARNING'}, "Invalid driven entry")
            return {'CANCELLED'}

        entry = props.driven_objs[i]
        obj = bpy.data.objects.get(entry.name)
        if not obj:
            self.report({'WARNING'}, f"Object not found: {entry.name}")
            return {'CANCELLED'}

        entry.locked = not entry.locked
        if entry.locked:
            set_trs_driver_mute(obj, False)
            state = "Locked (drivers active)"
        else:
            set_trs_driver_mute(obj, True)
            state = "Unlocked (drivers muted)"

        self.report({'INFO'}, f"{entry.name}: {state}")
        return {'FINISHED'}

class SDK_OT_RemoveDrivenEntry(bpy.types.Operator):
    """Remove a single driven object from the list and purge any stored keys for it."""
    bl_idname = "sdk.remove_driven_entry"
    bl_label = "Remove Driven Entry"

    item_index: bpy.props.IntProperty()

    def execute(self, context):
        props = context.scene.sdk_props
        i = self.item_index
        if i < 0 or i >= len(props.driven_objs):
            self.report({'WARNING'}, "Invalid driven entry")
            return {'CANCELLED'}

        obj_name = props.driven_objs[i].name

        # Purge matching stored keyframe entries
        for k in props.keys:
            for dv_index in range(len(k.driven_values) - 1, -1, -1):
                dv = k.driven_values[dv_index]
                if dv.name.startswith(obj_name + "|"):
                    k.driven_values.remove(dv_index)

        props.driven_objs.remove(i)
        self.report({'INFO'}, f"Removed driven entry: {obj_name}")
        return {'FINISHED'}

class SDK_OT_ClearDriversEntry(bpy.types.Operator):
    """Clear all T/R/S drivers on a single driven object (per-row button) and unlock it."""
    bl_idname = "sdk.clear_drivers_entry"
    bl_label = "Clear Drivers (Entry)"

    item_index: bpy.props.IntProperty()

    def execute(self, context):
        props = context.scene.sdk_props
        i = self.item_index
        if i < 0 or i >= len(props.driven_objs):
            self.report({'WARNING'}, "Invalid driven entry")
            return {'CANCELLED'}

        obj_name = props.driven_objs[i].name
        driven_obj = bpy.data.objects.get(obj_name)
        if not driven_obj:
            self.report({'WARNING'}, f"Object not found: {obj_name}")
            return {'CANCELLED'}

        removed = 0
        # Location X/Y/Z
        for idx in (0, 1, 2):
            try:
                if driven_obj.driver_remove("location", idx):
                    removed += 1
            except Exception:
                pass
        # Rotation X/Y/Z
        for idx in (0, 1, 2):
            try:
                if driven_obj.driver_remove("rotation_euler", idx):
                    removed += 1
            except Exception:
                pass
        # Scale X/Y/Z
        for idx in (0, 1, 2):
            try:
                if driven_obj.driver_remove("scale", idx):
                    removed += 1
            except Exception:
                pass

        props.driven_objs[i].locked = False
        self.report({'INFO'}, f"{obj_name}: cleared {removed} driver(s)")
        return {'FINISHED'}

class SDK_OT_SetDrivenKey(bpy.types.Operator):
    bl_idname = "sdk.set_driven_key"
    bl_label = "Key"
    bl_description = "Store current Driver/Driven values into memory"

    def execute(self, context):
        props = context.scene.sdk_props
        driver_obj = props.driver_obj
        driver_prop = props.driver_prop

        if not driver_obj or not driver_prop:
            self.report({'ERROR'}, "Missing driver setup")
            return {'CANCELLED'}

        try:
            driver_val = driver_obj.path_resolve(driver_prop)
        except Exception as e:
            self.report({'ERROR'}, f"Cannot read driver property: {e}")
            return {'CANCELLED'}

        keyframe = props.keys.add()
        keyframe.driver_value = driver_val

        for item in props.driven_objs:
            if not item.enabled:
                continue
            driven_obj = bpy.data.objects.get(item.name)
            if not driven_obj:
                continue

            if props.use_tx:
                dv = keyframe.driven_values.add()
                dv.name = f"{driven_obj.name}|location.x"
                dv.value = driven_obj.location[0]
            if props.use_ty:
                dv = keyframe.driven_values.add()
                dv.name = f"{driven_obj.name}|location.y"
                dv.value = driven_obj.location[1]
            if props.use_tz:
                dv = keyframe.driven_values.add()
                dv.name = f"{driven_obj.name}|location.z"
                dv.value = driven_obj.location[2]

            if props.use_rx:
                dv = keyframe.driven_values.add()
                dv.name = f"{driven_obj.name}|rotation_euler.x"
                dv.value = driven_obj.rotation_euler[0]
            if props.use_ry:
                dv = keyframe.driven_values.add()
                dv.name = f"{driven_obj.name}|rotation_euler.y"
                dv.value = driven_obj.rotation_euler[1]
            if props.use_rz:
                dv = keyframe.driven_values.add()
                dv.name = f"{driven_obj.name}|rotation_euler.z"
                dv.value = driven_obj.rotation_euler[2]

            if props.use_sx:
                dv = keyframe.driven_values.add()
                dv.name = f"{driven_obj.name}|scale.x"
                dv.value = driven_obj.scale[0]
            if props.use_sy:
                dv = keyframe.driven_values.add()
                dv.name = f"{driven_obj.name}|scale.y"
                dv.value = driven_obj.scale[1]
            if props.use_sz:
                dv = keyframe.driven_values.add()
                dv.name = f"{driven_obj.name}|scale.z"
                dv.value = driven_obj.scale[2]

        self.report({'INFO'}, f"Stored key at driver={driver_val}")
        return {'FINISHED'}

class SDK_OT_DoneDrivenKey(bpy.types.Operator):
    bl_idname = "sdk.done_driven_key"
    bl_label = "Done"
    bl_description = "Bake stored keys into drivers (unlocked entries merge with existing curves)"

    def find_fcurve(self, obj, data_path, index):
        ad = getattr(obj, "animation_data", None)
        if not ad or not ad.drivers:
            return None
        for fcu in ad.drivers:
            if fcu.data_path == data_path and fcu.array_index == index:
                return fcu
        return None

    def get_or_create_fcurve(self, obj, data_path, index):
        fcu = self.find_fcurve(obj, data_path, index)
        return fcu if fcu else obj.driver_add(data_path, index)

    def execute(self, context):
        props = context.scene.sdk_props
        driver_obj = props.driver_obj
        driver_prop = props.driver_prop

        if not props.keys:
            self.report({'ERROR'}, "No keys stored")
            return {'CANCELLED'}

        # Collect NEW mappings from the stored snapshots (per driven property)
        new_map = {}  # { "Obj|path.axis": [(drv_x, out_y), ...] }
        for k in props.keys:
            for dv in k.driven_values:
                new_map.setdefault(dv.name, []).append((k.driver_value, dv.value))

        # Build lock lookup
        lock_state = {item.name: item.locked for item in props.driven_objs}

        updated_objects = set()
        EPS = 1e-6

        for driven_id, new_pairs in new_map.items():
            obj_name, driven_prop = driven_id.split("|", 1)
            if lock_state.get(obj_name, False):
                continue

            obj = bpy.data.objects.get(obj_name)
            if not obj:
                continue

            # Resolve path + index
            if "." in driven_prop:
                data_path, axis = driven_prop.split(".")
                index = {"x": 0, "y": 1, "z": 2}[axis]
            else:
                data_path, index = driven_prop, 0

            # Start with existing keys (if any)
            merged = {}
            fcu_existing = self.find_fcurve(obj, data_path, index)
            if fcu_existing and len(fcu_existing.keyframe_points) > 0:
                for kp in fcu_existing.keyframe_points:
                    merged[float(kp.co[0])] = float(kp.co[1])

            # Overlay new keys (replace if x nearly equal)
            for x_new, y_new in new_pairs:
                replace_key = None
                for x_old in list(merged.keys()):
                    if abs(x_old - x_new) <= EPS:
                        replace_key = x_old
                        break
                if replace_key is not None:
                    del merged[replace_key]
                merged[x_new] = y_new

            # Create/update FCurve
            fcu = self.get_or_create_fcurve(obj, data_path, index)
            drv = fcu.driver
            drv.type = 'SCRIPTED'
            drv.expression = "var"

            # Reset variables
            while drv.variables:
                drv.variables.remove(drv.variables[0])
            var = drv.variables.new()
            var.name = "var"
            tgt = var.targets[0]
            tgt.id = driver_obj
            tgt.data_path = driver_prop

            # Remove modifiers
            for mod in list(fcu.modifiers):
                fcu.modifiers.remove(mod)

            # Rewrite merged keys
            try:
                fcu.keyframe_points.clear()
            except Exception:
                for i in range(len(fcu.keyframe_points) - 1, -1, -1):
                    fcu.keyframe_points.remove(fcu.keyframe_points[i])

            for x, y in sorted(merged.items(), key=lambda p: p[0]):
                kp = fcu.keyframe_points.insert(x, y)
                kp.interpolation = 'LINEAR'

            fcu.extrapolation = 'CONSTANT'
            fcu.update()
            updated_objects.add(obj_name)

        # Auto-lock and unmute updated objects
        for item in props.driven_objs:
            if item.name in updated_objects:
                item.locked = True
                o = bpy.data.objects.get(item.name)
                if o and o.animation_data:
                    for fcu in o.animation_data.drivers:
                        if fcu.data_path in {"location", "rotation_euler", "scale"} and fcu.array_index in {0,1,2}:
                            fcu.mute = False

        # Clear stored keys
        props.keys.clear()

        self.report({'INFO'}, "Drivers updated (merged existing keys with new keys) for unlocked entries")
        return {'FINISHED'}

# ------------------------------------------------
# Panel
# ------------------------------------------------
class SDK_PT_MainPanel(bpy.types.Panel):
    bl_label = "Set Driven Key"
    bl_idname = "SDK_PT_mainpanel"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Animation'

    def draw(self, context):
        layout = self.layout
        props = context.scene.sdk_props

        layout.label(text="Driver")
        layout.prop(props, "driver_obj")
        if props.driver_obj:
            layout.prop(props, "driver_prop")

        layout.separator()

        layout.label(text="Driven")
        layout.operator("sdk.add_driven_obj", text="Add Selected")

        split = layout.split(factor=0.5)
        col1 = split.column()
        col2 = split.column()

        # Column 1 header and list
        col1.label(text="Driven")
        for idx, item in enumerate(props.driven_objs):
            icon_id = "LOCKED" if item.locked else "UNLOCKED"
            row = col1.row(align=True)
            row.prop(item, "enabled", text="")
            row.label(text=item.name)
            # prev / next before lock
            op_prev = row.operator("sdk.prev_key_entry", text="", icon="TRIA_LEFT", emboss=False)
            op_prev.item_index = idx
            op_next = row.operator("sdk.next_key_entry", text="", icon="TRIA_RIGHT", emboss=False)
            op_next.item_index = idx
            # lock toggle
            op_lock = row.operator("sdk.toggle_lock_entry", text="", icon=icon_id, emboss=False)
            op_lock.item_index = idx
            # clear and trash
            op_clear = row.operator("sdk.clear_drivers_entry", text="", icon="CANCEL", emboss=False)
            op_clear.item_index = idx
            op_trash = row.operator("sdk.remove_driven_entry", text="", icon="TRASH", emboss=False)
            op_trash.item_index = idx

        # Column 2: 9 labeled highlight buttons
        col2.label(text="Channels")
        row1 = col2.row(align=True)
        row1.prop(props, "use_tx", toggle=True)
        row1.prop(props, "use_ty", toggle=True)
        row1.prop(props, "use_tz", toggle=True)

        row2 = col2.row(align=True)
        row2.prop(props, "use_rx", toggle=True)
        row2.prop(props, "use_ry", toggle=True)
        row2.prop(props, "use_rz", toggle=True)

        row3 = col2.row(align=True)
        row3.prop(props, "use_sx", toggle=True)
        row3.prop(props, "use_sy", toggle=True)
        row3.prop(props, "use_sz", toggle=True)

        layout.separator()
        row = layout.row(align=True)
        row.operator("sdk.set_driven_key", text="Key", icon="KEY_HLT")
        row.operator("sdk.done_driven_key", text="Done", icon="CHECKMARK")

# ------------------------------------------------
# Registration
# ------------------------------------------------
classes = (
    SDKDriven,
    SDKDrivenValue,
    SDKKeyframe,
    SDKProperties,
    SDK_OT_AddDrivenObj,
    SDK_OT_PrevKeyEntry,   # <-- new
    SDK_OT_NextKeyEntry,   # <-- new
    SDK_OT_ToggleLockEntry,
    SDK_OT_RemoveDrivenEntry,
    SDK_OT_ClearDriversEntry,
    SDK_OT_SetDrivenKey,
    SDK_OT_DoneDrivenKey,
    SDK_PT_MainPanel,
)

def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.Scene.sdk_props = bpy.props.PointerProperty(type=SDKProperties)

def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
    del bpy.types.Scene.sdk_props

if __name__ == "__main__":
    register()
