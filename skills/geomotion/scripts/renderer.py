from pathlib import Path

import moderngl as gl
import numpy as np
from PIL import Image
from terrain import DATA, atlas, window


class Renderer:
    def __init__(self, film, w):
        self.size = (w, w * 16 // 9)
        self.ctx = c = gl.create_standalone_context(require=330)
        self.rt = c.simple_framebuffer(self.size)
        self.rt.use()
        p = c.program(
            vertex_shader="""#version 330
   in vec2 coord;out vec2 screen;
   void main(){screen=coord*vec2(.5625,1.);gl_Position=vec4(coord,0.,1.);}""",
            fragment_shader=Path(__file__).with_name("earth.glsl").read_text(),
        )
        self.vao = c.vertex_array(
            p, [(c.buffer(np.array([[-1, -1], [3, -1], [-1, 3]], "f")), "2f", "coord")]
        )
        self.textures = []
        center = film["center"]

        def bind(name, arr, repeat=False):
            tex = c.texture(
                (arr.shape[1], arr.shape[0]),
                arr.shape[-1] if arr.ndim == 3 else 1,
                arr.tobytes(),
                dtype="f2" if arr.dtype == np.float16 else "f1",
            )
            tex.build_mipmaps()
            tex.repeat_x = tex.repeat_y = repeat
            unit = len(self.textures)
            tex.use(unit)
            p[name].value = unit
            self.textures.append(tex)

        for name in ["earth", "cloud"]:
            bind(
                name,
                np.array(
                    Image.open(DATA / (name + ".jpg")).convert(
                        "RGB" if name == "earth" else "L"
                    )
                ),
                True,
            )
        for z, key, uniform in [(8, "coarse", "farTile"), (11, "fine", "nearTile")]:
            bind(key, atlas(center, z))
            p[uniform].value = window(center, z)
        p["bounds"].value = tuple(film.get("detail_bounds", [-181, 1, -180, 0]))
        bind(
            "detail",
            np.array(Image.open(DATA / "satellite.jpg").convert("RGB"))
            if "detail_bounds" in film
            else np.zeros((1, 1, 3), "B"),
        )

    def frame(self, cam):
        p = self.vao.program
        for k, v in vars(cam).items():
            if k in p:
                p[k].value = tuple(v) if isinstance(v, np.ndarray) else float(v)
        self.vao.render()
        return Image.frombytes(
            "RGB", self.size, self.rt.read(components=4), "raw", "RGBX", 0, -1
        )
