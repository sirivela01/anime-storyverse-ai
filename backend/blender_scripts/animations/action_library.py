import math
from mathutils import Euler, Vector


def key_bone(pb, frame: int, loc=None, rot_deg=None):
    if loc is not None:
        pb.location = Vector(loc)
        pb.keyframe_insert(data_path="location", frame=frame)
    if rot_deg is not None:
        pb.rotation_euler = Euler(tuple(math.radians(a) for a in rot_deg), "XYZ")
        pb.keyframe_insert(data_path="rotation_euler", frame=frame)


def _forward_vec(yaw_deg: float) -> Vector:
    rad = math.radians(yaw_deg)
    # Character faces +Y at yaw=0; +Z rotation turns left (-X) in Blender
    return Vector((-math.sin(rad), math.cos(rad), 0.0))


def apply_action_sequence(
    arm_obj,
    slash_arc,
    actions: list,
    fps: int,
    total_frames: int,
    initial_pos=None,
    initial_yaw: float = 0.0,
):
    """
    Apply a sequence of skeletal actions seamlessly across the timeline.
    Returns list of (frame, world_pos) checkpoints for camera tracking.
    """
    pb = arm_obj.pose.bones
    pos = Vector(initial_pos) if initial_pos is not None else Vector((0.0, -5.0, 0.0))
    yaw = float(initial_yaw)
    track_points = [(1, pos.copy())]

    if slash_arc is not None:
        slash_arc.hide_render = True
        slash_arc.keyframe_insert(data_path="hide_render", frame=1)

    if not actions:
        actions = [{"type": "idle", "start": 0.0, "end": total_frames / max(1, fps)}]

    for idx, act in enumerate(actions):
        atype = (act.get("type") or "idle").lower()
        f_start = max(1, int(round(float(act.get("start", 0.0)) * fps)) + (1 if idx == 0 else 0))
        f_end = min(total_frames, max(f_start + 2, int(round(float(act.get("end", 3.0)) * fps))))
        dur = max(1, f_end - f_start)
        fwd = _forward_vec(yaw)

        if atype == "idle":
            for f in range(f_start, f_end + 1, 6):
                phase = ((f - f_start) / max(1, fps)) * 2.5
                breath = math.sin(phase) * 2.0
                key_bone(pb["root"], f, loc=pos, rot_deg=(0, 0, yaw))
                key_bone(pb["hips"], f, loc=(0, 0, 0), rot_deg=(2, 0, 0))
                key_bone(pb["spine"], f, rot_deg=(2 + breath, 0, 0))
                key_bone(pb["chest"], f, rot_deg=(2 + breath, 0, 0))
                key_bone(pb["head"], f, rot_deg=(-2, 0, math.sin(phase * 0.5) * 4))
                key_bone(pb["thigh.L"], f, rot_deg=(4, 0, 4))
                key_bone(pb["shin.L"], f, rot_deg=(-6, 0, 0))
                key_bone(pb["foot.L"], f, rot_deg=(2, 0, 0))
                key_bone(pb["thigh.R"], f, rot_deg=(-4, 0, -4))
                key_bone(pb["shin.R"], f, rot_deg=(-6, 0, 0))
                key_bone(pb["foot.R"], f, rot_deg=(2, 0, 0))
                key_bone(pb["upper_arm.L"], f, rot_deg=(6, 0, 10))
                key_bone(pb["forearm.L"], f, rot_deg=(18, 0, 0))
                key_bone(pb["upper_arm.R"], f, rot_deg=(8, 0, -12))
                key_bone(pb["forearm.R"], f, rot_deg=(20, 0, 0))
                key_bone(pb["hand.R"], f, rot_deg=(0, 0, 0))

        elif atype == "walk":
            dist = (dur / fps) * 1.35
            start_pos = pos.copy()
            step_frames = 9
            for f in range(f_start, f_end + 1, 3):
                t = (f - f_start) / dur
                cur = start_pos + fwd * (t * dist)
                phase = ((f - f_start) / step_frames) * math.pi
                bob = abs(math.sin(phase)) * 0.045
                key_bone(pb["root"], f, loc=cur, rot_deg=(0, 0, yaw))
                key_bone(pb["hips"], f, loc=(0, bob, 0), rot_deg=(2, 0, math.sin(phase) * 4))
                key_bone(pb["spine"], f, rot_deg=(4, 0, -math.sin(phase) * 3))
                key_bone(pb["chest"], f, rot_deg=(2, 0, -math.sin(phase) * 4))
                key_bone(pb["head"], f, rot_deg=(-4, 0, 0))

                swing = math.sin(phase) * 32
                knee_l = max(0, -math.cos(phase)) * 38
                knee_r = max(0, math.cos(phase)) * 38
                key_bone(pb["thigh.L"], f, rot_deg=(swing, 0, 0))
                key_bone(pb["shin.L"], f, rot_deg=(-knee_l, 0, 0))
                key_bone(pb["foot.L"], f, rot_deg=(knee_l * 0.4, 0, 0))

                key_bone(pb["thigh.R"], f, rot_deg=(-swing, 0, 0))
                key_bone(pb["shin.R"], f, rot_deg=(-knee_r, 0, 0))
                key_bone(pb["foot.R"], f, rot_deg=(knee_r * 0.4, 0, 0))

                key_bone(pb["upper_arm.L"], f, rot_deg=(-swing * 0.75, 0, 8))
                key_bone(pb["forearm.L"], f, rot_deg=(18, 0, 0))
                key_bone(pb["upper_arm.R"], f, rot_deg=(swing * 0.55 - 10, 0, -10))
                key_bone(pb["forearm.R"], f, rot_deg=(25, 0, 0))
                key_bone(pb["hand.R"], f, rot_deg=(0, 0, 0))
            pos = start_pos + fwd * dist

        elif atype == "run":
            dist = (dur / fps) * 2.8
            start_pos = pos.copy()
            step_frames = 6
            for f in range(f_start, f_end + 1, 2):
                t = (f - f_start) / dur
                cur = start_pos + fwd * (t * dist)
                phase = ((f - f_start) / step_frames) * math.pi
                bob = abs(math.sin(phase)) * 0.08
                key_bone(pb["root"], f, loc=cur, rot_deg=(0, 0, yaw))
                key_bone(pb["hips"], f, loc=(0, bob, 0), rot_deg=(8, 0, math.sin(phase) * 7))
                key_bone(pb["spine"], f, rot_deg=(14, 0, -math.sin(phase) * 6))
                key_bone(pb["chest"], f, rot_deg=(10, 0, -math.sin(phase) * 8))
                key_bone(pb["head"], f, rot_deg=(-18, 0, 0))

                swing = math.sin(phase) * 58
                knee_l = max(0, -math.cos(phase)) * 75 + 10
                knee_r = max(0, math.cos(phase)) * 75 + 10
                key_bone(pb["thigh.L"], f, rot_deg=(swing, 0, 0))
                key_bone(pb["shin.L"], f, rot_deg=(-knee_l, 0, 0))
                key_bone(pb["foot.L"], f, rot_deg=(15, 0, 0))

                key_bone(pb["thigh.R"], f, rot_deg=(-swing, 0, 0))
                key_bone(pb["shin.R"], f, rot_deg=(-knee_r, 0, 0))
                key_bone(pb["foot.R"], f, rot_deg=(15, 0, 0))

                key_bone(pb["upper_arm.L"], f, rot_deg=(-swing * 0.9, 0, 12))
                key_bone(pb["forearm.L"], f, rot_deg=(65, 0, 0))
                key_bone(pb["upper_arm.R"], f, rot_deg=(swing * 0.7 - 15, 0, -14))
                key_bone(pb["forearm.R"], f, rot_deg=(55, 0, 0))
                key_bone(pb["hand.R"], f, rot_deg=(-15, 0, 0))
            pos = start_pos + fwd * dist

        elif atype == "jump":
            dist = 2.6
            start_pos = pos.copy()
            f_crouch = f_start + max(2, int(dur * 0.18))
            f_land = f_start + max(f_crouch - f_start + 4, int(dur * 0.85))
            f_apex = (f_crouch + f_land) // 2

            key_bone(pb["root"], f_crouch, loc=start_pos + fwd * 0.25, rot_deg=(0, 0, yaw))
            key_bone(pb["hips"], f_crouch, loc=(0, -0.24, 0), rot_deg=(15, 0, 0))
            key_bone(pb["spine"], f_crouch, rot_deg=(20, 0, 0))
            key_bone(pb["chest"], f_crouch, rot_deg=(10, 0, 0))
            key_bone(pb["head"], f_crouch, rot_deg=(-20, 0, 0))
            key_bone(pb["thigh.L"], f_crouch, rot_deg=(55, 0, 0))
            key_bone(pb["shin.L"], f_crouch, rot_deg=(-85, 0, 0))
            key_bone(pb["thigh.R"], f_crouch, rot_deg=(55, 0, 0))
            key_bone(pb["shin.R"], f_crouch, rot_deg=(-85, 0, 0))
            key_bone(pb["upper_arm.L"], f_crouch, rot_deg=(-45, 0, 15))
            key_bone(pb["upper_arm.R"], f_crouch, rot_deg=(-45, 0, -15))

            for f in range(f_crouch + 2, f_land, 2):
                u = (f - f_crouch) / max(1, f_land - f_crouch)
                z_arc = 4.0 * 1.55 * u * (1.0 - u)
                cur = start_pos + fwd * (0.25 + u * (dist - 0.25)) + Vector((0, 0, z_arc))
                key_bone(pb["root"], f, loc=cur, rot_deg=(0, 0, yaw))
                key_bone(pb["hips"], f, loc=(0, 0, 0), rot_deg=(-10 + u * 20, 0, 0))
                key_bone(pb["spine"], f, rot_deg=(-8, 0, 0))
                key_bone(pb["chest"], f, rot_deg=(5, 0, 0))
                key_bone(pb["head"], f, rot_deg=(5, 0, 0))
                key_bone(pb["thigh.L"], f, rot_deg=(48, 0, 0))
                key_bone(pb["shin.L"], f, rot_deg=(-70, 0, 0))
                key_bone(pb["thigh.R"], f, rot_deg=(-15, 0, 0))
                key_bone(pb["shin.R"], f, rot_deg=(-35, 0, 0))
                key_bone(pb["upper_arm.L"], f, rot_deg=(115, 0, 28))
                key_bone(pb["forearm.L"], f, rot_deg=(20, 0, 0))
                key_bone(pb["upper_arm.R"], f, rot_deg=(95, 0, -28))
                key_bone(pb["forearm.R"], f, rot_deg=(25, 0, 0))

            track_points.append((f_apex, start_pos + fwd * (dist * 0.5) + Vector((0, 0, 1.4))))

            end_pos = start_pos + fwd * dist
            key_bone(pb["root"], f_land, loc=end_pos, rot_deg=(0, 0, yaw))
            key_bone(pb["hips"], f_land, loc=(0, -0.22, 0), rot_deg=(12, 0, 0))
            key_bone(pb["thigh.L"], f_land, rot_deg=(50, 0, 0))
            key_bone(pb["shin.L"], f_land, rot_deg=(-78, 0, 0))
            key_bone(pb["thigh.R"], f_land, rot_deg=(50, 0, 0))
            key_bone(pb["shin.R"], f_land, rot_deg=(-78, 0, 0))

            key_bone(pb["root"], f_end, loc=end_pos, rot_deg=(0, 0, yaw))
            key_bone(pb["hips"], f_end, loc=(0, -0.04, 0), rot_deg=(4, 0, -15))
            key_bone(pb["spine"], f_end, rot_deg=(6, 0, 10))
            key_bone(pb["chest"], f_end, rot_deg=(4, 0, 12))
            key_bone(pb["head"], f_end, rot_deg=(-4, 0, -6))
            key_bone(pb["thigh.L"], f_end, rot_deg=(20, 0, 6))
            key_bone(pb["shin.L"], f_end, rot_deg=(-25, 0, 0))
            key_bone(pb["thigh.R"], f_end, rot_deg=(-18, 0, -6))
            key_bone(pb["shin.R"], f_end, rot_deg=(-15, 0, 0))
            pos = end_pos

        elif atype == "turn":
            turn_deg = float(act.get("angle_deg", 90.0))
            start_yaw = yaw
            f_mid = (f_start + f_end) // 2
            key_bone(pb["root"], f_start, loc=pos, rot_deg=(0, 0, start_yaw))
            key_bone(pb["hips"], f_start, loc=(0, -0.04, 0), rot_deg=(4, 0, 0))
            key_bone(pb["thigh.L"], f_mid, rot_deg=(24, 0, 10))
            key_bone(pb["shin.L"], f_mid, rot_deg=(-35, 0, 0))
            key_bone(pb["root"], f_mid, loc=pos, rot_deg=(0, 0, start_yaw + turn_deg * 0.55))
            key_bone(pb["chest"], f_mid, rot_deg=(6, 0, turn_deg * 0.15))

            yaw = start_yaw + turn_deg
            key_bone(pb["root"], f_end, loc=pos, rot_deg=(0, 0, yaw))
            key_bone(pb["hips"], f_end, loc=(0, 0, 0), rot_deg=(2, 0, 0))
            key_bone(pb["chest"], f_end, rot_deg=(2, 0, 0))
            key_bone(pb["thigh.L"], f_end, rot_deg=(6, 0, 4))
            key_bone(pb["shin.L"], f_end, rot_deg=(-8, 0, 0))

        elif atype == "draw_sword":
            f_reach = f_start + max(2, int(dur * 0.35))
            f_ready = f_end
            # Reach back/left hip
            key_bone(pb["root"], f_start, loc=pos, rot_deg=(0, 0, yaw))
            key_bone(pb["hips"], f_reach, loc=(0, -0.06, 0), rot_deg=(6, 0, 22))
            key_bone(pb["chest"], f_reach, rot_deg=(8, 0, 18))
            key_bone(pb["upper_arm.R"], f_reach, rot_deg=(45, -30, 55))
            key_bone(pb["forearm.R"], f_reach, rot_deg=(75, 0, 0))
            key_bone(pb["upper_arm.L"], f_reach, rot_deg=(30, 0, 20))
            # Sweep out to ready guard
            key_bone(pb["root"], f_ready, loc=pos, rot_deg=(0, 0, yaw))
            key_bone(pb["hips"], f_ready, loc=(0, -0.05, 0), rot_deg=(5, 0, -20))
            key_bone(pb["spine"], f_ready, rot_deg=(6, 0, 10))
            key_bone(pb["chest"], f_ready, rot_deg=(4, 0, 14))
            key_bone(pb["head"], f_ready, rot_deg=(-4, 0, -8))
            key_bone(pb["upper_arm.R"], f_ready, rot_deg=(55, 10, -25))
            key_bone(pb["forearm.R"], f_ready, rot_deg=(45, 0, 0))
            key_bone(pb["hand.R"], f_ready, rot_deg=(-10, 0, 0))
            key_bone(pb["upper_arm.L"], f_ready, rot_deg=(38, 0, 24))
            key_bone(pb["forearm.L"], f_ready, rot_deg=(50, 0, 0))

        elif atype == "sword_slash":
            start_pos = pos.copy()
            f_windup = f_start + max(2, int(dur * 0.28))
            f_strike = f_start + max(f_windup - f_start + 2, int(dur * 0.48))
            f_follow = f_start + max(f_strike - f_start + 2, int(dur * 0.68))

            key_bone(pb["root"], f_windup, loc=start_pos, rot_deg=(0, 0, yaw))
            key_bone(pb["hips"], f_windup, loc=(0, -0.06, 0), rot_deg=(6, 0, -38))
            key_bone(pb["spine"], f_windup, rot_deg=(5, 0, -18))
            key_bone(pb["chest"], f_windup, rot_deg=(-5, 0, -24))
            key_bone(pb["head"], f_windup, rot_deg=(0, 0, 35))
            key_bone(pb["upper_arm.R"], f_windup, rot_deg=(135, -35, -45))
            key_bone(pb["forearm.R"], f_windup, rot_deg=(60, 0, 0))
            key_bone(pb["hand.R"], f_windup, rot_deg=(15, 0, 0))
            key_bone(pb["upper_arm.L"], f_windup, rot_deg=(55, 0, 25))
            key_bone(pb["forearm.L"], f_windup, rot_deg=(50, 0, 0))

            lunge_pos = start_pos + fwd * 0.90
            key_bone(pb["root"], f_strike, loc=lunge_pos, rot_deg=(0, 0, yaw))
            key_bone(pb["hips"], f_strike, loc=(0, -0.14, 0), rot_deg=(14, 0, 32))
            key_bone(pb["spine"], f_strike, rot_deg=(16, 0, 22))
            key_bone(pb["chest"], f_strike, rot_deg=(14, 0, 28))
            key_bone(pb["head"], f_strike, rot_deg=(-12, 0, -28))
            key_bone(pb["thigh.L"], f_strike, rot_deg=(52, 0, 10))
            key_bone(pb["shin.L"], f_strike, rot_deg=(-65, 0, 0))
            key_bone(pb["thigh.R"], f_strike, rot_deg=(-38, 0, -10))
            key_bone(pb["shin.R"], f_strike, rot_deg=(-15, 0, 0))
            key_bone(pb["upper_arm.R"], f_strike, rot_deg=(62, 45, 55))
            key_bone(pb["forearm.R"], f_strike, rot_deg=(12, 0, 0))
            key_bone(pb["hand.R"], f_strike, rot_deg=(-25, 0, 0))
            key_bone(pb["upper_arm.L"], f_strike, rot_deg=(-25, 0, 35))
            key_bone(pb["forearm.L"], f_strike, rot_deg=(30, 0, 0))

            finish_pos = start_pos + fwd * 0.98
            key_bone(pb["root"], f_follow, loc=finish_pos, rot_deg=(0, 0, yaw))
            key_bone(pb["hips"], f_follow, loc=(0, -0.10, 0), rot_deg=(10, 0, 26))
            key_bone(pb["chest"], f_follow, rot_deg=(8, 0, 20))
            key_bone(pb["upper_arm.R"], f_follow, rot_deg=(45, 25, 42))
            key_bone(pb["forearm.R"], f_follow, rot_deg=(18, 0, 0))

            key_bone(pb["root"], f_end, loc=finish_pos, rot_deg=(0, 0, yaw))
            key_bone(pb["hips"], f_end, loc=(0, -0.09, 0), rot_deg=(8, 0, 24))
            key_bone(pb["chest"], f_end, rot_deg=(6, 0, 18))
            key_bone(pb["upper_arm.R"], f_end, rot_deg=(42, 22, 40))

            if slash_arc is not None:
                slash_pos = lunge_pos + fwd * 0.25 + Vector((0.15, 0.0, 1.15))
                slash_arc.location = slash_pos
                slash_arc.rotation_euler = (
                    math.radians(-22),
                    math.radians(15),
                    math.radians(yaw - 30),
                )
                slash_arc.keyframe_insert(data_path="location", frame=f_strike - 4)
                slash_arc.keyframe_insert(data_path="rotation_euler", frame=f_strike - 4)
                slash_arc.hide_render = True
                slash_arc.keyframe_insert(data_path="hide_render", frame=max(1, f_strike - 4))
                slash_arc.hide_render = False
                slash_arc.keyframe_insert(data_path="hide_render", frame=max(1, f_strike - 2))
                slash_arc.keyframe_insert(data_path="hide_render", frame=min(total_frames, f_strike + 6))
                slash_arc.hide_render = True
                slash_arc.keyframe_insert(data_path="hide_render", frame=min(total_frames, f_strike + 8))

            pos = finish_pos

        elif atype == "defend":
            # Braced combat guard: sword held diagonally across chest
            f_guard = f_start + max(2, int(dur * 0.25))
            for f in (f_start, f_guard, f_end):
                key_bone(pb["root"], f, loc=pos, rot_deg=(0, 0, yaw))
                key_bone(pb["hips"], f, loc=(0, -0.08, 0), rot_deg=(8, 0, -24))
                key_bone(pb["spine"], f, rot_deg=(8, 0, 12))
                key_bone(pb["chest"], f, rot_deg=(6, 0, 18))
                key_bone(pb["head"], f, rot_deg=(-6, 0, -10))
                key_bone(pb["thigh.L"], f, rot_deg=(30, 0, 10))
                key_bone(pb["shin.L"], f, rot_deg=(-40, 0, 0))
                key_bone(pb["thigh.R"], f, rot_deg=(-25, 0, -10))
                key_bone(pb["shin.R"], f, rot_deg=(-20, 0, 0))
                key_bone(pb["upper_arm.R"], f, rot_deg=(72, -35, 38))
                key_bone(pb["forearm.R"], f, rot_deg=(78, 0, 0))
                key_bone(pb["hand.R"], f, rot_deg=(-20, 25, 0))
                key_bone(pb["upper_arm.L"], f, rot_deg=(62, 15, -22))
                key_bone(pb["forearm.L"], f, rot_deg=(82, 0, 0))

        elif atype == "hit_react":
            # Impact recoil backward, then stagger recovery
            f_hit = f_start + max(2, int(dur * 0.25))
            f_rec = f_end
            recoil_pos = pos - fwd * 0.55

            key_bone(pb["root"], f_start, loc=pos, rot_deg=(0, 0, yaw))
            key_bone(pb["root"], f_hit, loc=recoil_pos, rot_deg=(0, 0, yaw))
            key_bone(pb["hips"], f_hit, loc=(0, -0.10, 0), rot_deg=(-14, 0, 18))
            key_bone(pb["spine"], f_hit, rot_deg=(-22, 0, 12))
            key_bone(pb["chest"], f_hit, rot_deg=(-20, 0, 14))
            key_bone(pb["head"], f_hit, rot_deg=(-28, 0, -15))
            key_bone(pb["upper_arm.L"], f_hit, rot_deg=(45, 0, 48))
            key_bone(pb["forearm.L"], f_hit, rot_deg=(20, 0, 0))
            key_bone(pb["upper_arm.R"], f_hit, rot_deg=(35, 0, -52))
            key_bone(pb["forearm.R"], f_hit, rot_deg=(25, 0, 0))
            key_bone(pb["thigh.L"], f_hit, rot_deg=(36, 0, 8))
            key_bone(pb["shin.L"], f_hit, rot_deg=(-45, 0, 0))

            key_bone(pb["root"], f_rec, loc=recoil_pos, rot_deg=(0, 0, yaw))
            key_bone(pb["hips"], f_rec, loc=(0, -0.04, 0), rot_deg=(6, 0, 0))
            key_bone(pb["spine"], f_rec, rot_deg=(8, 0, 0))
            key_bone(pb["chest"], f_rec, rot_deg=(6, 0, 0))
            key_bone(pb["head"], f_rec, rot_deg=(-6, 0, 0))
            key_bone(pb["upper_arm.L"], f_rec, rot_deg=(20, 0, 16))
            key_bone(pb["upper_arm.R"], f_rec, rot_deg=(32, 0, -20))
            pos = recoil_pos

        track_points.append((f_end, pos.copy()))

    return track_points
