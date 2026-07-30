import * as THREE from "three";
import {OrbitControls} from "three/examples/jsm/controls/OrbitControls.js";
import {GLTFLoader} from "three/examples/jsm/loaders/GLTFLoader.js";

export async function loadViewer(container: HTMLElement, url: string) {
  if (!url.startsWith("/api/v1/artifacts/")) throw new Error("Unsafe model URL");
  const scene = new THREE.Scene();
  scene.background = new THREE.Color(0x30343b);
  const camera = new THREE.PerspectiveCamera(45, 1, 0.01, 1000);
  const renderer = new THREE.WebGLRenderer({antialias: true});
  container.appendChild(renderer.domElement);
  const controls = new OrbitControls(camera, renderer.domElement);
  controls.enableDamping = true; // orbit, zoom, and pan remain enabled.
  scene.add(new THREE.HemisphereLight(0xffffff, 0x334455, 2));
  const gltf = await new GLTFLoader().loadAsync(url);
  scene.add(gltf.scene);
  const box = new THREE.Box3().setFromObject(gltf.scene);
  if (box.isEmpty()) throw new Error("Model bounds are empty");
  const center = box.getCenter(new THREE.Vector3());
  const size = box.getSize(new THREE.Vector3());
  const distance = Math.max(size.x, size.y, size.z) / Math.tan(Math.PI/8) * .7;
  camera.position.set(center.x + distance, center.y - distance, center.z + distance*.6);
  const initialPosition = camera.position.clone();
  controls.target.copy(center); controls.update();
  const initialTarget = center.clone();
  function resize() {
    const width=container.clientWidth, height=container.clientHeight;
    renderer.setSize(width,height,false); camera.aspect=width/height;
    camera.updateProjectionMatrix();
  }
  addEventListener("resize",resize); resize();
  renderer.setAnimationLoop(()=>{controls.update();renderer.render(scene,camera)});
  return {
    scene,camera,controls,bounds:box,
    resetCamera() {
      camera.position.copy(initialPosition);
      controls.target.copy(initialTarget);
      controls.update();
    },
    setWireframe(enabled:boolean) {
      gltf.scene.traverse(object => {
        const mesh = object as THREE.Mesh;
        if (!mesh.isMesh) return;
        const materials = Array.isArray(mesh.material) ? mesh.material : [mesh.material];
        materials.forEach(material => {
          if (material && "wireframe" in material) {
            (material as THREE.MeshStandardMaterial).wireframe = enabled;
          }
        });
      });
    },
    setGrid(enabled:boolean) {
      const existing=scene.getObjectByName("studio-grid");
      if(existing)scene.remove(existing);
      if(enabled) {
        const helper=new THREE.GridHelper(
          Math.max(size.x,size.y,size.z)*2.5,20,0x58616e,0x303844
        );
        helper.name="studio-grid";
        helper.position.z=box.min.z;
        scene.add(helper);
      }
    },
    dispose() {
      renderer.setAnimationLoop(null);
      removeEventListener("resize",resize);
      controls.dispose();
      renderer.dispose();
      renderer.domElement.remove();
    },
  };
}
