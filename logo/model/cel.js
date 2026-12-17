import * as T from 'three';

// Directional cel bands in camera space. Smooth only a pixel at each boundary.
export const cel = new T.ShaderMaterial({
  uniforms: {
    paper:{value:new T.Color(0xfff8eb)},
    shade:{value:new T.Color(0xeadecf)},
    edge:{value:new T.Color(0xd7c5b8)}
  },
  vertexShader:`
    varying vec3 N;
    void main() {
      N = normalMatrix * normal;
      gl_Position = projectionMatrix * modelViewMatrix * vec4(position,1.);
    }`,
  fragmentShader:`
    varying vec3 N;
    uniform vec3 paper, shade, edge;
    void main() {
      float key = dot(normalize(N),normalize(vec3(.48,.76,.85)));
      float aa = max(fwidth(key)*.65,.001);
      vec3 base = mix(edge,shade,smoothstep(-.43-aa,-.43+aa,key));
      gl_FragColor = vec4(mix(base,paper,smoothstep(-aa,aa,key)),1.);
      #include <colorspace_fragment>
    }`
});

export const ink = new T.MeshBasicMaterial({color:0x2e2b30});
// Draw expanded backfaces behind the whole character. The depth buffer hides
// interior seams even as ears move independently of the head.
const outline = new T.ShaderMaterial({
  side:T.BackSide,
  uniforms:{color:{value:new T.Color(0x3e3739)}},
  vertexShader:`
    void main() {
      vec4 v = modelViewMatrix * vec4(position,1.);
      v.xyz += normalize(normalMatrix * normal)*.039;
      v.z -= 3.;
      gl_Position = projectionMatrix * v;
    }`,
  fragmentShader:`
    uniform vec3 color;
    void main() {
      gl_FragColor = vec4(color,1.);
      #include <colorspace_fragment>
    }`
});

export function shell(geometry) {
  const body = new T.Mesh(geometry,cel);
  body.add(new T.Mesh(geometry,outline));
  return body;
}
