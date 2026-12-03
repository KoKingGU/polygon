extends RefCounted
## Круглый деревянный щит с металлическим ободом — собирается из примитивов кодом
## и крепится к кисти левой руки. Положение и поворот относительно кисти — OFFSET и ROT_DEG.

const BONE := "LeftHand"
const RADIUS := 0.3
## Положение щита в позе покоя скелета (T-поза): вперёд от кисти и чуть вбок, м.
const FORWARD := 0.12
const OUTWARD := 0.0
const UP := 0.0

const WOOD := Color(0.42, 0.28, 0.17)
const METAL := Color(0.55, 0.56, 0.6)


## Крепит щит к кисти. model — корень модели (персонаж смотрит в её +Z).
## Щит ставится в позе покоя лицом вперёд: когда рука опускается, он остаётся повернут вперёд.
static func attach(skel: Skeleton3D, model: Node3D) -> Node3D:
	if skel == null:
		return null
	var bone := skel.find_bone(BONE)
	if bone < 0:
		return null
	var holder := BoneAttachment3D.new()
	holder.name = "ShieldAttachment"
	holder.bone_name = BONE
	skel.add_child(holder)
	# Направления модели (вперёд, вверх, влево) в координатах скелета.
	var to_skel := (model.global_transform.affine_inverse() * skel.global_transform).basis.inverse()
	var fwd := (to_skel * Vector3.BACK).normalized()
	var up := (to_skel * Vector3.UP).normalized()
	var left := up.cross(fwd).normalized()
	var rest := skel.get_bone_global_rest(bone)
	var want := Transform3D(Basis(left, fwd, -up), rest.origin + fwd * FORWARD + left * OUTWARD + up * UP)
	var shield := build()
	shield.transform = rest.affine_inverse() * want
	holder.add_child(shield)
	return shield


## Щит: ось диска — локальная +Y (лицевая сторона смотрит в +Y).
static func build() -> Node3D:
	var root := Node3D.new()
	root.name = "Shield"
	var disc := CylinderMesh.new()
	disc.top_radius = RADIUS
	disc.bottom_radius = RADIUS
	disc.height = 0.05
	disc.radial_segments = 20
	disc.rings = 1
	root.add_child(_mesh(disc, WOOD, Vector3.ZERO))
	var rim := TorusMesh.new()
	rim.inner_radius = RADIUS - 0.03
	rim.outer_radius = RADIUS + 0.015
	rim.rings = 20
	rim.ring_segments = 6
	root.add_child(_mesh(rim, METAL, Vector3.ZERO))
	var boss := SphereMesh.new()
	boss.radius = 0.08
	boss.height = 0.1
	boss.radial_segments = 12
	boss.rings = 4
	boss.is_hemisphere = true
	root.add_child(_mesh(boss, METAL, Vector3(0.0, 0.025, 0.0)))
	return root


static func _mesh(mesh: Mesh, color: Color, pos: Vector3) -> MeshInstance3D:
	var mi := MeshInstance3D.new()
	mi.mesh = mesh
	var mat := StandardMaterial3D.new()
	mat.albedo_color = color
	mat.roughness = 0.6 if color == METAL else 0.9
	mat.metallic = 0.6 if color == METAL else 0.0
	mi.material_override = mat
	mi.position = pos
	return mi
