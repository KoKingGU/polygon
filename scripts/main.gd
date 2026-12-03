extends Node3D
## Корень сцены. Пол «бесконечный»: квадрат пола переезжает вслед за игроком
## (клетки рисуются в мировых координатах, поэтому движения пола не видно).

@onready var _player: Node3D = $Player
@onready var _floor_mesh: Node3D = $Ground/Mesh
@onready var _version: Label = $UI/Version


func _ready() -> void:
	_version.text = "Polygon · " + BuildInfo.VERSION


func _process(_delta: float) -> void:
	var p := _player.global_position
	_floor_mesh.global_position = Vector3(snappedf(p.x, 4.0), 0.0, snappedf(p.z, 4.0))
