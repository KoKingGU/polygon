extends SceneTree
## Скриншот сцены: godot -s tools/snap.gd -- <out.png> [anim] [yaw]
func _init():
	var args := OS.get_cmdline_user_args()
	var out := args[0] if args.size() > 0 else "/tmp/snap.png"
	var anim := args[1] if args.size() > 1 else ""
	var yaw := float(args[2]) if args.size() > 2 else 180.0
	var dist := float(args[3]) if args.size() > 3 else 0.0
	var cam_yaw := float(args[4]) if args.size() > 4 else 0.0
	var scene = load("res://scenes/main.tscn").instantiate()
	if dist > 0.0:
		scene.get_node("CameraRig").distance = dist
		scene.get_node("CameraRig").yaw_deg = cam_yaw
	root.add_child(scene)
	var body = scene.get_node("Player/Body")
	body.rotation_degrees.y = yaw
	scene.get_node("Player").set_physics_process(false)
	for i in 10: await process_frame
	if anim != "":
		var ap: AnimationPlayer = body.find_child("AnimationPlayer", true, false)
		ap.play(anim); ap.seek(ap.get_animation(anim).length * 0.4, true); ap.pause()
	for i in 20: await process_frame
	root.get_viewport().get_texture().get_image().save_png(out)
	quit()
