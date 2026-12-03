extends CharacterBody3D
## Стартовый персонаж: бег / шаг, поворот по направлению движения, комбо из трёх ударов мечом.
## Модель — рыцарь из Storangel (assets/characters/knight), щит добавляется кодом (scripts/shield.gd).
##
## Управление: WASD / стрелки — бег, Shift — шагом, J или левая кнопка мыши — удар (до 3 подряд).

const SHIELD := preload("res://scripts/shield.gd")

@export var camera_rig: Node3D
@export var run_speed := 5.5
@export var walk_speed := 2.2
@export var acceleration := 40.0
@export var turn_speed := 14.0
@export var with_shield := true

## Удары: анимация, когда можно нажать следующий удар (с), рывок вперёд [от, до, скорость].
const COMBO := [
	{"anim": "Attack1", "next": 0.38, "lunge": [0.12, 0.38, 5.0]},
	{"anim": "Attack2", "next": 0.44, "lunge": [0.20, 0.40, 2.0]},
	{"anim": "Attack3", "next": 99.0, "lunge": [0.10, 0.33, 4.5]},
]

const RUN_ANIM_SPEED := 5.5   # скорость, под которую сделана анимация бега
const WALK_ANIM_SPEED := 1.8

@onready var _body: Node3D = $Body
var _anim: AnimationPlayer
var _gravity: float = ProjectSettings.get_setting("physics/3d/default_gravity")
var _swing := -1          # номер текущего удара (-1 — не бьёт)
var _swing_t := 0.0
var _swing_len := 0.0
var _swing_next := false  # нажали удар во время удара — продолжить комбо


func _ready() -> void:
	_anim = _body.find_child("AnimationPlayer", true, false) as AnimationPlayer
	if _anim:
		for n in ["Idle", "Walk", "Run"]:
			if _anim.has_animation(n):
				_anim.get_animation(n).loop_mode = Animation.LOOP_LINEAR
	if with_shield:
		var skels := _body.find_children("*", "Skeleton3D", true, false)
		if not skels.is_empty():
			SHIELD.attach(skels[0] as Skeleton3D, _body.get_child(0) as Node3D)
	_play("Idle", 1.0)


func _physics_process(delta: float) -> void:
	var input := Input.get_vector("move_left", "move_right", "move_forward", "move_back")
	var dir := Vector3(input.x, 0.0, input.y)
	if camera_rig:
		dir = dir.rotated(Vector3.UP, camera_rig.global_rotation.y)
	dir = dir.normalized() * minf(input.length(), 1.0)
	var speed := walk_speed if Input.is_action_pressed("walk") else run_speed

	var target := dir * speed
	if _swing >= 0:
		target = _lunge_velocity()
	velocity.x = move_toward(velocity.x, target.x, acceleration * delta)
	velocity.z = move_toward(velocity.z, target.z, acceleration * delta)
	velocity.y = -0.1 if is_on_floor() else velocity.y - _gravity * delta
	move_and_slide()

	_update_attack(delta, Input.is_action_just_pressed("attack"), dir)
	if _swing >= 0:
		return

	if dir.length_squared() > 0.001:
		_body.rotation.y = lerp_angle(_body.rotation.y, atan2(dir.x, dir.z), clampf(turn_speed * delta, 0.0, 1.0))

	var v := Vector2(velocity.x, velocity.z).length()
	if v > 3.5:
		_play("Run", clampf(v / RUN_ANIM_SPEED, 0.7, 1.6))
	elif v > 0.3:
		_play("Walk", clampf(v / WALK_ANIM_SPEED, 0.6, 2.0))
	else:
		_play("Idle", 1.0)


func _update_attack(delta: float, pressed: bool, dir: Vector3) -> void:
	if _swing < 0:
		if pressed:
			_start_swing(0, dir)
		return
	_swing_t += delta
	if pressed:
		_swing_next = true
	var s: Dictionary = COMBO[_swing]
	if _swing_next and _swing + 1 < COMBO.size() and _swing_t >= float(s.next):
		_start_swing(_swing + 1, dir)
	elif _swing_t >= _swing_len:
		_swing = -1


func _start_swing(i: int, dir: Vector3) -> void:
	var a := str(COMBO[i].anim)
	if _anim == null or not _anim.has_animation(a):
		return
	if dir.length_squared() > 0.001:
		_body.rotation.y = atan2(dir.x, dir.z)  # бьём туда, куда зажато направление
	_swing = i
	_swing_t = 0.0
	_swing_next = false
	_swing_len = _anim.get_animation(a).length
	_anim.speed_scale = 1.0
	_anim.play(a, 0.06)
	_anim.seek(0.0, true)


func _lunge_velocity() -> Vector3:
	var l: Array = COMBO[_swing].lunge
	if _swing_t >= float(l[0]) and _swing_t <= float(l[1]):
		return Vector3(sin(_body.rotation.y), 0.0, cos(_body.rotation.y)) * float(l[2])
	return Vector3.ZERO


func _play(anim_name: String, speed_scale: float) -> void:
	if _anim == null or not _anim.has_animation(anim_name):
		return
	if _anim.current_animation != anim_name:
		_anim.play(anim_name, 0.15)
	_anim.speed_scale = speed_scale
