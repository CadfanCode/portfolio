# Third-party assets

- **Parrot** (`src/assets/models/parrot.glb`) — by Poly by Google, licensed
  [CC-BY 3.0](https://creativecommons.org/licenses/by/3.0/), via
  [Poly Pizza](https://poly.pizza/m/dfNjMLtO0pd). Mesh unmodified; the skeleton
  and skin weights in `src/parrot/parrotRig.ts` are applied at runtime, and the
  plumage texture is recoloured from red to green at runtime by
  `src/parrot/parrotTexture.ts`.
- **Sailboat A** (`src/assets/models/traffic/sailboat-a.glb`) — by Poly by
  Google, licensed [CC-BY 3.0](https://creativecommons.org/licenses/by/3.0/),
  via [Poly Pizza](https://poly.pizza/m/7AOnch2wREC). Mesh unmodified; scaled
  and oriented at runtime by `src/scene/traffic/normalise.ts`.
- **Sailboat B** (`src/assets/models/traffic/sailboat-b.glb`) — by jeremy,
  licensed [CC-BY 3.0](https://creativecommons.org/licenses/by/3.0/), via
  [Poly Pizza](https://poly.pizza/m/5u49Hzbo5WH). Mesh unmodified; scaled and
  oriented at runtime by `src/scene/traffic/normalise.ts`.
- **Tug** (`src/assets/models/traffic/tug.glb`) — by Poly by Google, licensed
  [CC-BY 3.0](https://creativecommons.org/licenses/by/3.0/), via
  [Poly Pizza](https://poly.pizza/m/eEbXA8_6MeJ). Mesh unmodified; scaled and
  oriented at runtime by `src/scene/traffic/normalise.ts`.
- **Steamer** (`src/assets/models/traffic/steamer.glb`) — by jeremy, licensed
  [CC-BY 3.0](https://creativecommons.org/licenses/by/3.0/), via
  [Poly Pizza](https://poly.pizza/m/aOikPp4rz68). Mesh unmodified; scaled and
  oriented at runtime by `src/scene/traffic/normalise.ts`.
- **Ferry** (`src/assets/models/traffic/ferry.glb`) — by Poly by Google,
  licensed [CC-BY 3.0](https://creativecommons.org/licenses/by/3.0/), via
  [Poly Pizza](https://poly.pizza/m/cPiY_8RZMHE). Mesh unmodified; scaled and
  oriented at runtime by `src/scene/traffic/normalise.ts`.
- **Skipper body** (`blender/skipper/refs/body-base.glb`, built into
  `src/assets/models/skipper/skipper-*.glb`) — a MakeHuman base mesh and targets,
  generated with the [MPFB](https://static.makehumancommunity.org/mpfb.html)
  Blender add-on, which the MakeHuman Community releases under
  [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/). Attribution is not
  required; credit is given anyway. The body is reduced and rigged by
  `blender/skipper/body.py` and dressed, textured and animated by
  `blender/skipper/character.py`, so the committed mesh is the only part of it that
  came from MPFB.
