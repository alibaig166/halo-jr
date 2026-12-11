# STL files

Every 3D-printed part of Halo Jr. Material: **PLA**.

| File | Qty | Infill | Walls | About | Where it goes |
|---|---|---|---|---|---|
| lamp_lower_base_v5.stl | 1 | 15% | 3 | 367 g | Sits on the desk. The upper base drops into its 10 mm lip. |
| lamp_upper_base_v5.stl | 1 | 15% | 3 | 215 g | Upside down (flat face up) inside the lower base lip. Holds the base-turn servo. |
| lamp_arm_mount_v1.stl | 1 | 10% | 3 | 52 g | On the base-turn servo horn, 25 mm behind the base centre. Holds the two post tubes. |
| robot_turret_v2.stl | 1 | 10% | 3 | 142 g | On the post tubes. Holds the upper-arm servo (left tower) and the forearm servo (right tower). |
| robot_boom_yoke_v1.stl | 1 | 10% | 3 | 66 g | Left tower, turned 180°. Carries the upper-arm tubes and the upper-arm spring lug. |
| robot_crank_yoke_v1.stl | 1 | 10% | 3 | 42 g | Right tower. Its crank pin drives the push rod; its outer lug takes the forearm spring. |
| robot_elbow_block_v1.stl | 1 | 10% | 3 | 46 g | Top of the upper-arm tubes. The forearm hub pivots on it. |
| robot_forearm_hub_stacked_v2.stl | 1 | 10% | 3 | 71 g | Pivots on the elbow block. Lever pin takes the push rod; ear takes the head spring. |
| robot_rod_end_v1.stl | 2 | 10% | 3 | 10 g | Both ends of the push rod. |
| hinge_stacked_housing_v4.stl | 1 | 10% | 3 | 45 g | Wrist: top of the forearm tubes. Holds the head-tilt servo. |
| robot_head_yoke_v1.stl | 1 | 10% | 3 | 49 g | On the head servo. Its posts slide into the head shell; its drum takes the head-spring cord. |
| head_shell_v4.stl | 1 | 10% | 3 | 256 g | The head. The light shines out of the wide end. |
| iris_cover_v2.stl | 1 | 10% | 2 | 69 g | Front ring of the head, over the blades. |
| iris_ring_v2.stl | 1 | 10% | 2 | 51 g | Turns to open and close the blades. |
| iris_blade_v2.stl | 8 | 10% | 2 | 4 g each | Each blade pivots on a pin in the head rim. |
| cam_pan_bracket_v2.stl | 1 | 5% | 2 | 12 g | On the side of the head; camera left/right servo. |
| cam_tilt_yoke_v2.stl | 1 | 5% | 2 | 17 g | Holds the camera on the pan bracket; camera up/down. |
| hinge_idler_spacer_v2.stl | 3 | 5% | 2 | 1 g | On the idler bolts of both turret yokes and the head yoke. |

**Slicer settings:** 0.28 mm layers, 3 top / 3 bottom layers, tree supports touching the build plate only.
Keep 3 walls and at least 10% infill on the parts that carry load (arm and joints).

**Bed size:** most parts fit a 180 mm printer. The lower base (197 mm) and the head shell (191 × 229 mm) need a bigger bed.

`head_shell_v4.stl` is the newer, lighter head (about 38% less plastic, same fit). Let your slicer repair it on import
(most do this automatically). `head_shell_v3_original.stl` is the older, heavier head; it fits the same parts.
