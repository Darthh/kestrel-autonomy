"""Trains the small network that finds aircraft in KestrelNav's downward camera, and tests it on an airfield it has never seen.

    python tools/train_overhead.py            needs torch, numpy and Pillow; about five minutes on a graphics card

It learns from Miramar, San Diego International, the larger aircraft of the county's civil airfields and the northern ramp of North Island, with streets, houses
and hills to know what is not an aircraft, and is tested on the rest of North Island. Labels: overhead_labels.py. src/overhead.cpp runs the result, dashboard/live/assets/nav/overhead.bin:
for each layer the four 32-bit numbers inputs, outputs, stride and spacing, then its weights (outputs x inputs x 3 x 3) and constants as
32-bit floats. overhead.json beside it holds the classes and what the test found."""
import json
import struct
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F
from PIL import Image

from overhead_labels import CLASSES, LIGHT, labels, runways

ROOT = Path(__file__).parent.parent
BEAM, OUT = ROOT / "dashboard/live/assets/beam", ROOT / "dashboard/live/assets/nav"
PX = 1.664  # pixels a metre
PATCH, CROP, STRIDE = 400, 192, 4
TEST = (3300, 6100, -11500, -9500)  # North Island south of its northern ramp: west, east, south, north
FULLY = [(8500, 14500, 7700, 10000), (5100, 5650, -9450, -9100)]  # Miramar and that ramp, where every aircraft has its label
# inputs, outputs, stride, spacing
LAYERS = [(3, 12, 2, 1), (12, 20, 2, 1), (20, 28, 1, 1), (28, 28, 1, 2), (28, 28, 1, 2), (28, 28, 1, 2), (28, 28, 1, 1), (28, len(CLASSES), 1, 1)]
NEAR = 8.0  # metres within which it is the labelled aircraft
FALSE = 1.0  # false alarms a square kilometre of the training ground may have: it sets the score that counts as found
device = "cuda" if torch.cuda.is_available() else "cpu"


class Photos:
    def __init__(self, area):
        self.area, self.meta, self.tiles = area, json.loads((BEAM / area / "site.json").read_text()), {}
        self.w, self.h = self.meta["size"]

    def tile(self, col, row):
        if (col, row) not in self.tiles:
            file = BEAM / self.area / f"photo-{row:02}{col:02}.avif"
            self.tiles[col, row] = np.asarray(Image.open(file).convert("RGB")) if file.exists() else None
        return self.tiles[col, row]

    def patch(self, x, y, size=PATCH):
        """A square of the photo round a place, and whether all of it is there."""
        out, half = np.zeros((size, size, 3), np.uint8), size / 2 / PX
        u0, v0 = round((x + self.w / 2) * PX - size / 2), round((self.h / 2 - y) * PX - size / 2)
        whole = True
        for row in range(int((self.h / 2 - y - half) // 1000), int((self.h / 2 - y + half) // 1000) + 1):
            for col in range(int((x - half + self.w / 2) // 1000), int((x + half + self.w / 2) // 1000) + 1):
                tile = self.tile(col, row)
                if tile is None:
                    whole = False
                    continue
                a, b = max(u0, col * 1664), max(v0, row * 1664)
                c, d = min(u0 + size, (col + 1) * 1664), min(v0 + size, (row + 1) * 1664)
                if a < c and b < d:
                    out[b - v0:d - v0, a - u0:c - u0] = tile[b - row * 1664:d - row * 1664, a - col * 1664:c - col * 1664]
        return out, whole


def inside(box, x, y):
    return box[0] < x < box[1] and box[2] < y < box[3]


def patches(rng):
    """Pictures, and for each its aircraft (class, right and down of the middle in pixels) and whether the rest is known to hold none."""
    pictures, marks, known = [], [], []
    for area, spots in labels().items():
        photos, home = Photos(area), area == "san-diego"
        train = [s for s in spots if not (home and inside(TEST, s[1], s[2]))]
        full = lambda x, y: home and any(inside(box, x, y) for box in FULLY)
        near_test = lambda x, y: home and inside((TEST[0] - 500, TEST[1] + 500, TEST[2] - 500, TEST[3] + 500), x, y)
        places = {}  # by tile, so that each is read once
        light = [s[1:3] for s in train if s[0] == LIGHT]
        strips = [np.array(a) + (np.array(b) - a) * share for a, b in runways()[area] for share in np.linspace(0.03, 0.97, 14)]
        for x, y in [*(light[k] for k in rng.choice(len(light), 60, replace=False)), *strips]:
            places.setdefault((int((x + photos.w / 2) // 1000), int((photos.h / 2 - y) // 1000)), []).append((x, y, False))
        for _, x, y, _ in (s for s in train if s[0] != LIGHT):
            places.setdefault((int((x + photos.w / 2) // 1000), int((photos.h / 2 - y) // 1000)), []).append((x, y, full(x, y)))
        for row, line in enumerate(photos.meta["kinds"]):
            for col, kind in enumerate(line):
                for _ in range(4 if kind == "2" else 0):
                    x, y = col * 1000 + rng.uniform(125, 875) - photos.w / 2, photos.h / 2 - row * 1000 - rng.uniform(125, 875)
                    if not near_test(x, y) and (full(x, y) or all(abs(s[1] - x) + abs(s[2] - y) > 500 for s in spots)):
                        places.setdefault((col, row), []).append((x, y, True))

        def cut(item):
            own = Photos(area)
            return [(place, *own.patch(*place[:2])) for place in item[1]]

        with ThreadPoolExecutor(8) as pool:
            for (x, y, sure), picture, whole in (one for many in pool.map(cut, places.items()) for one in many):
                if whole:
                    pictures.append(picture)
                    marks.append([(k, (sx - x) * PX, (y - sy) * PX) for k, sx, sy, _ in train if max(abs(sx - x), abs(sy - y)) * PX < PATCH / 2])
                    known.append(sure)
    return torch.from_numpy(np.stack(pictures)).permute(0, 3, 1, 2), marks, np.array(known)


class Net(torch.nn.Module):
    def __init__(self):
        super().__init__()
        self.layers = torch.nn.ModuleList(torch.nn.Conv2d(i, o, 3, stride=s, padding=d, dilation=d) for i, o, s, d in LAYERS)
        torch.nn.init.constant_(self.layers[-1].bias, -4.0)

    def forward(self, x):
        for layer in self.layers[:-1]:
            x = F.relu(layer(x))
        return self.layers[-1](x)


def batch(pictures, marks, known, hard, rng, count):
    """Pictures turned, scaled, mirrored and lit at random, with the map of where their aircraft are and what counts."""
    empty = np.array([all(kind == LIGHT for kind, _, _ in m) for m in marks])
    pick = np.concatenate([rng.choice(np.flatnonzero(~empty), count // 2), rng.choice(np.flatnonzero(empty), count - count // 2, p=hard / hard.sum())])
    turn, scale, flip = rng.uniform(0, 2 * np.pi, count), rng.uniform(0.85, 1.18, count), rng.choice([-1, 1], count)
    shift = rng.uniform(-60, 60, (count, 2))
    c, s = np.cos(turn), np.sin(turn)
    turned = np.stack([np.stack([c * flip, -s], 1), np.stack([s * flip, c], 1)], 1) / scale[:, None, None]  # from the crop to the patch, pixels
    grid = np.concatenate([turned * CROP / PATCH, shift[:, :, None] * 2 / PATCH], 2)
    x = pictures[torch.as_tensor(pick, device=pictures.device)].float() / 255
    x = F.grid_sample(x, F.affine_grid(torch.tensor(grid, dtype=torch.float32, device=device), (count, 3, CROP, CROP), align_corners=False), align_corners=False)
    light = torch.tensor(rng.normal(1, 0.16, (count, 1, 1, 1)) * rng.normal(1, 0.05, (count, 3, 1, 1)), dtype=torch.float32, device=device)
    x = ((x - 0.5) * torch.tensor(rng.uniform(0.75, 1.3, (count, 1, 1, 1)), dtype=torch.float32, device=device) + 0.5) * light + torch.randn_like(x) * 0.015
    side, cells = CROP // STRIDE, torch.arange(CROP // STRIDE, device=device) * STRIDE + 1.5
    truth = torch.zeros(count * len(CLASSES), side, side, device=device)
    counts = torch.tensor(known[pick], dtype=torch.float32, device=device)[:, None, None, None].repeat(1, 1, side, side)
    spots = [(i, kind, *(np.linalg.solve(turned[i], np.array([px, py]) - shift[i]) + CROP / 2)) for i, k in enumerate(pick) for kind, px, py in marks[k]]
    if spots:
        spots = torch.tensor(np.array(spots), dtype=torch.float32, device=device)
        i, kind = spots[:, 0].long(), spots[:, 1].long()
        far = (cells[None, None, :] - spots[:, 2, None, None]) ** 2 + (cells[None, :, None] - spots[:, 3, None, None]) ** 2
        small = kind == LIGHT
        truth.index_reduce_(0, (i * len(CLASSES) + kind)[~small], torch.exp(-far / (2 * 5.0**2))[~small], "amax")
        counts[:, 0].index_reduce_(0, i[~small], (far < 22**2).float()[~small], "amax")
        counts[:, 0].index_reduce_(0, i[small], -(far < 16**2).float()[small] * 2 + 1, "amin")
    return x, truth.view(count, len(CLASSES), side, side), counts


def loss_of(out, truth, counts):
    p = torch.sigmoid(out).clamp(1e-4, 1 - 1e-4)
    there = truth > 0.8
    # A civil airfield has aircraft without a label. What the network is sure of there is left out, as are light aircraft.
    counts = torch.where((counts < 0) | ((counts == 0) & (p.max(1, keepdim=True)[0] > 0.8)), 0.0, 1.0)
    focal = torch.where(there, -((1 - p) ** 2) * torch.log(p), -((1 - truth) ** 4) * p**2 * torch.log(1 - p))
    return (focal * counts).sum() / there.sum().clamp(min=1)


def peaks(net, pictures):
    """The scores that stand out in each picture, 0 elsewhere."""
    with torch.no_grad():
        for some in pictures.split(64):
            best = torch.sigmoid(net(some.to(device).float() / 255 - 0.5)).max(1, keepdim=True)[0]
            yield (best * (best == F.max_pool2d(best, 5, 1, 2))).flatten(1)


def detect(net, picture, sure):
    """[(class, score, x, y in pixels), ...] in a picture (height, width, 3), as src/overhead.cpp finds them."""
    with torch.no_grad():
        score = torch.sigmoid(net(torch.tensor(picture, device=device).permute(2, 0, 1)[None].float() / 255 - 0.5))[0]
    best, kind = score.max(0)
    top = (best == F.max_pool2d(best[None], 5, 1, 2)[0]) & (best >= sure)
    return [(int(kind[v, u]), float(best[v, u]), int(u) * STRIDE + 1.5, int(v) * STRIDE + 1.5) for v, u in top.nonzero().tolist()]


def test(net, sure=0.5):
    """How the network does over North Island's ramps, in squares as large as the camera's picture."""
    photos, spots = Photos("san-diego"), [s for s in labels()["san-diego"] if inside(TEST, s[1], s[2])]
    found, wrong, right_kind, false = 0, 0, 0, 0
    size, shown = 384, 0
    for x in np.arange(TEST[0] + 115, TEST[1], 200):
        for y in np.arange(TEST[2] + 115, TEST[3], 200):
            here = [s for s in spots if abs(s[1] - x) <= 100 and abs(s[2] - y) <= 100]
            picture, whole = photos.patch(x, y, size)
            if not whole:
                continue
            shown += 1
            hits = [(k, x + (u - size / 2) / PX, y - (v - size / 2) / PX) for k, _, u, v in detect(net, picture, sure)]
            for s in here:
                near = min(hits, key=lambda h: np.hypot(h[1] - s[1], h[2] - s[2]), default=None)
                if near and np.hypot(near[1] - s[1], near[2] - s[2]) < NEAR:
                    found, right_kind = found + 1, right_kind + (near[0] == s[0])
                else:
                    wrong += 1
            false += sum(bool(abs(h[1] - x) <= 100 and abs(h[2] - y) <= 100 and all(np.hypot(h[1] - s[1], h[2] - s[2]) >= NEAR for s in spots)) for h in hits)
    return {"aircraft": found + wrong, "found": found, "right_class": right_kind, "false": false, "square_km": round(shown * 0.04, 2)}


def main():
    rng = np.random.default_rng(4)
    torch.manual_seed(4)
    pictures, marks, known = patches(rng)
    print(f"{len(pictures)} pictures, {sum(any(k != LIGHT for k, _, _ in m) for m in marks)} with aircraft", flush=True)
    pictures, net = pictures.to(device), Net().to(device)
    steps = 14000
    optimizer = torch.optim.AdamW(net.parameters(), 3e-3, weight_decay=1e-3)
    rate = torch.optim.lr_scheduler.OneCycleLR(optimizer, 4e-3, steps)
    empty = torch.tensor([all(kind == LIGHT for kind, _, _ in m) for m in marks], device=device)
    plain = torch.tensor([not m for m in marks], device=device)[empty].cpu().numpy() & known[empty.cpu().numpy()]  # surely without any
    hard = np.ones(int(empty.sum()))  # how often each picture without aircraft is shown: more often where it is mistaken for one
    for step in range(steps):
        x, truth, counts = batch(pictures, marks, known, hard, rng, 64)
        loss = loss_of(net(x - 0.5), truth, counts)
        optimizer.zero_grad()
        loss.backward()
        optimizer.step()
        rate.step()
        if step % 1000 == 999:
            hard = torch.cat([p.max(1)[0] for p in peaks(net, pictures[empty])]).cpu().numpy().astype(float) ** 2 + 0.02
            hard[~plain] = 0.3
            print(step + 1, round(loss.item(), 3), flush=True)
    scores = torch.cat([p.flatten() for p in peaks(net, pictures[empty][torch.as_tensor(plain, device=device)])])
    sure = round(torch.topk(scores, max(1, int(FALSE * plain.sum() * (PATCH / PX / 1000) ** 2)))[0][-1].item(), 3)
    result = test(net, sure)
    print("found from", sure, result, "and at 0.5", test(net), flush=True)
    OUT.mkdir(exist_ok=True)
    with open(OUT / "overhead.bin", "wb") as out:
        for shape, layer in zip(LAYERS, net.layers):
            out.write(struct.pack("<4i", *shape))
            out.write(layer.weight.detach().cpu().numpy().astype("<f4").tobytes() + layer.bias.detach().cpu().numpy().astype("<f4").tobytes())
    (OUT / "overhead.json").write_text(json.dumps({"classes": CLASSES, "sure": sure, "test": {"place": "North Island", **result}}, indent=1) + "\n")
    # What the C++ must find too: a piece of the test's photo, and the network's answer.
    picture, _ = Photos("san-diego").patch(4920, -10300, 160)
    folder = ROOT / "tests/data"
    folder.mkdir(exist_ok=True)
    (folder / "overhead_north_island.rgb").write_bytes(picture.tobytes())
    (folder / "overhead_north_island.txt").write_text("".join(f"{k} {p:.4f} {u} {v}\n" for k, p, u, v in detect(net, picture, sure)))


if __name__ == "__main__":
    main()
