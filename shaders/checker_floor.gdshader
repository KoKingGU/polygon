// Пол-«прототип»: шахматная клетка в мировых координатах + тонкая сетка.
// Клетки не тянутся при масштабировании меша — размер задаётся tile_size (м).
shader_type spatial;

uniform vec4 color_a : source_color = vec4(0.215, 0.282, 0.365, 1.0);
uniform vec4 color_b : source_color = vec4(0.192, 0.255, 0.333, 1.0);
uniform vec4 line_color : source_color = vec4(0.235, 0.305, 0.39, 1.0);
uniform float tile_size = 1.5;
uniform float line_width = 0.008;   // доля клетки
uniform float subgrid = 0.0;       // мелкая сетка внутри клетки (0 — выключить)
uniform float subgrid_strength = 0.02;

varying vec3 world_pos;

void vertex() {
	world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

float grid_line(vec2 uv, float w) {
	vec2 f = abs(fract(uv) - 0.5);
	vec2 d = fwidth(uv);
	vec2 l = smoothstep(vec2(0.5 - w) - d, vec2(0.5 - w), f);
	return max(l.x, l.y);
}

void fragment() {
	vec2 uv = world_pos.xz / tile_size;
	vec2 cell = floor(uv);
	float checker = mod(cell.x + cell.y, 2.0);
	vec3 c = mix(color_a.rgb, color_b.rgb, checker);
	c = mix(c, line_color.rgb, grid_line(uv, line_width));
	if (subgrid > 0.0) {
		c += subgrid_strength * grid_line(uv * subgrid, line_width * subgrid * 0.5);
	}
	ALBEDO = c;
	ROUGHNESS = 0.85;
	SPECULAR = 0.2;
}
