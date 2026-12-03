extends Node3D
## Камера сверху под углом, плавно следует за персонажем.
## Ракурс настраивается прямо в инспекторе (узел CameraRig) — меняй числа и смотри результат.

@export var target: Node3D
@export var follow_speed := 6.0
@export var yaw_deg := 0.0        # поворот вокруг вертикали (0 — смотрим строго «на север»)
@export var pitch_deg := 60.0     # наклон вниз от горизонта (90 — строго сверху)
@export var distance := 16.0      # расстояние от камеры до персонажа, м
@export var fov := 34.0           # угол обзора камеры
@export var look_height := 0.8    # куда смотрит камера: высота над ногами персонажа

@onready var _camera: Camera3D = $Camera3D


func _ready() -> void:
	apply_view()
	if target:
		global_position = target.global_position


## Ставит камеру по yaw_deg / pitch_deg / distance.
func apply_view() -> void:
	rotation = Vector3(0.0, deg_to_rad(yaw_deg), 0.0)
	var p := deg_to_rad(pitch_deg)
	_camera.position = Vector3(0.0, look_height + sin(p) * distance, cos(p) * distance)
	_camera.rotation = Vector3(-p, 0.0, 0.0)
	_camera.fov = fov


func _process(delta: float) -> void:
	if target:
		global_position = global_position.lerp(target.global_position, clampf(follow_speed * delta, 0.0, 1.0))
