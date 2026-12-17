extends SceneTree
## Runs only the repository's procedural scene, with no imported scripts or assets.

var body: RigidBody3D
var samples: Array[Dictionary] = []
var output: String
var seed_value: int
var start_height: float
var radius := 0.15
var bounce := 0.0

func _initialize() -> void:
	var args := OS.get_cmdline_user_args()
	if args.size() != 2 or not args[1].is_valid_int():
		quit(2)
		return
	output = args[0]
	seed_value = int(args[1])
	call_deferred("build_scene")

func build_scene() -> void:
	Engine.physics_ticks_per_second = 60
	var rng := RandomNumberGenerator.new()
	rng.seed = seed_value
	start_height = rng.randf_range(0.8, 1.3)
	bounce = rng.randf_range(0.15, 0.45)
	var world := Node3D.new()
	root.add_child(world)
	var floor_body := StaticBody3D.new()
	var floor_shape := CollisionShape3D.new()
	var slab := BoxShape3D.new()
	slab.size = Vector3(12, 0.2, 12)
	floor_shape.shape = slab
	floor_body.add_child(floor_shape)
	floor_body.position.y = -0.1
	world.add_child(floor_body)
	body = RigidBody3D.new()
	body.mass = rng.randf_range(0.1, 2.0)
	body.position = Vector3(0, start_height, 0)
	body.can_sleep = false
	body.continuous_cd = true
	body.linear_damp_mode = RigidBody3D.DAMP_MODE_REPLACE
	body.linear_damp = 0.0
	var material := PhysicsMaterial.new()
	material.bounce = bounce
	body.physics_material_override = material
	var sphere := SphereShape3D.new()
	sphere.radius = radius
	var collider := CollisionShape3D.new()
	collider.shape = sphere
	body.add_child(collider)
	world.add_child(body)
	body.linear_velocity = Vector3(0.1, 0.0, 0.0)
	physics_frame.connect(record_frame)

func record_frame() -> void:
	var tick := samples.size()
	samples.append({
		"tick": tick,
		"time_s": tick / 60.0,
		"position_m": [body.position.x, body.position.y, body.position.z],
		"velocity_m_s": [body.linear_velocity.x, body.linear_velocity.y, body.linear_velocity.z],
	})
	if samples.size() < 150:
		return
	var file := FileAccess.open(output, FileAccess.WRITE)
	if file == null:
		quit(3)
		return
	file.store_string(JSON.stringify({
		"environment": "godot.rigid_drop@1",
		"seed": seed_value,
		"axes": "right-handed Y-up",
		"gravity_m_s2": 9.81,
		"initial_height_m": start_height,
		"radius_m": radius,
		"mass_kg": body.mass,
		"restitution": bounce,
		"frames": samples,
	}) + "\n")
	file.close()
	quit()
