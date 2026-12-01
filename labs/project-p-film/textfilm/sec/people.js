// Real human figures: the rigged, animated mannequin (Xbot), cloned per person, re-coloured, and posed by bones.
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { clone } from 'three/addons/utils/SkeletonUtils.js';

let base = null;
export async function load() {
  if (!base) base = await new GLTFLoader().loadAsync('/models/Xbot.glb');
  return base;
}
export function animationNames() { return base.animations.map(a => a.name); }

// one person: { root, mixer, bone(name), play(name) }
export function person(skin = 0x8a6a52) {
  const root = clone(base.scene);
  const mat = new THREE.MeshStandardMaterial({ color: skin, roughness: 0.7, metalness: 0 });
  root.traverse(o => { if (o.isMesh) { o.material = mat; o.frustumCulled = false; } });
  const mixer = new THREE.AnimationMixer(root);
  const bones = {};
  root.traverse(o => { if (o.isBone) bones[o.name.replace('mixamorig', '').replace(':', '')] = o; });
  const play = (name, speed = 1) => {
    const clip = base.animations.find(a => a.name === name);
    if (clip) { const a = mixer.clipAction(clip); a.timeScale = speed; a.play(); }
  };
  return { root, mixer, bones, play, mat };
}
