#version 440
// The Pixel screen's ground (qml/PixelBackdrop.qml): a lattice of dots like the display's unlit LEDs (every fourth one
// a little brighter, as on the Grid clock face), lit warm around the display as if its light spills onto them.
// Moving, slowly: a ring of light goes out from the display every few seconds, and the odd dot glows and fades.
layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;
layout(std140, binding = 0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    vec2 size;      // the item, in px
    vec2 centre;    // the display's middle, in px
    float t;        // seconds
    float pitch;    // dot spacing, px
    vec4 warm;      // the light's colour
};
float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
void main() {
    vec2 px = qt_TexCoord0 * size;
    vec2 cell = floor(px / pitch);
    vec2 mid = (cell + 0.5) * pitch;
    float d = length(mid - centre);
    float g = max(0.0, 1.0 - d / 900.0); g = g * g * g;                       // the spill of light
    float wave = fract(t / 7.0 - d / 1500.0);                                  // a ring going out, every 7 s
    float ring = smoothstep(0.0, 0.035, wave) * (1.0 - smoothstep(0.035, 0.11, wave)) * max(0.0, 1.0 - d / 1300.0);
    float h = hash(cell);
    float tw = max(0.0, sin(6.2832 * (t / (9.0 + 9.0 * h) + h)));              // a few dots glow and fade
    tw = pow(tw, 40.0) * step(0.94, hash(cell + 7.3));
    bool major = mod(cell.x, 4.0) < 0.5 && mod(cell.y, 4.0) < 0.5;
    float a = 0.05 + (major ? 0.06 : 0.0) + 0.75 * g + 0.32 * ring + 0.35 * tw;
    float r = 1.5 + 0.8 * g + 0.6 * ring + 0.5 * tw;
    float dotA = 1.0 - smoothstep(r - 0.6, r + 0.6, length(px - mid));
    float lit = clamp(g * 1.4 + ring * 0.9 + tw * 0.6, 0.0, 1.0);             // warm where it's lit, white elsewhere
    vec3 c = mix(vec3(1.0), warm.rgb, lit);
    vec3 bg = vec3(0.039, 0.039, 0.047);
    fragColor = vec4(mix(bg, c, clamp(a, 0.0, 1.0) * dotA), 1.0) * qt_Opacity;
}
