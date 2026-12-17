#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Raiden's MK teleport, cut for one sprite (his art: mkinputs.RTELE_STEPS).

MK draws two silhouettes at once in it (extracted/mk_moves_raiden/teleport): his
own, dissolving where he stood (to the legs, the feet, a pool on the floor), and
another rising behind his opponent (the feet, the legs, the body) - one sprite
can't. Cut apart, he shows the first where he stood, then (moved: mkinputs
RTELE_AT) the second there. MK's camera pans as he goes (his opponent's sprites
drift 1 px a frame from frame 16, as the same shapes in the capture do), so each
part keeps the place MK drew it at in the fight's world, not on the screen: an
anchor where he stood (MK's stance, pose 0) or where he lands (his stance there,
pose 15), less the pan by the frame the pose first shows. The rising parts face
his opponent: stored mirrored (facing right; he is turned round there).

    mkrtele.py   -> extracted/mk_moves_raiden/teleport_split/ (indexed in his MK
                    palette, facing right; anchors: his feet, his head's x)
"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from inputs import ROOT

D = os.path.join(ROOT, 'extracted', 'mk_moves_raiden')
SPLIT = 180                    # x between the two silhouettes (where he stood: 47-135; over there: 247-319)
PAN_FROM, PAN = 16, 1          # MK's camera: px a frame from this frame of the capture on
CROP_DOWN = 15                 # px a frame keeps below its anchor (scorpion_full.kept_window: FOOT_DROP + 8)
# (capture pose, part): 'all' the whole pose, 'here' where he stood, 'there' where he lands
PARTS = [(3, 'all'), (4, 'all'), (5, 'all'),                  # the crouch, his silhouette
         (6, 'here'), (8, 'here'), (10, 'here'), (11, 'here'),  # it dissolves: the legs, the feet, a pool
         (6, 'there'), (8, 'there'), (11, 'there')]   # the other rises: the feet, the legs ... him
# (its body, MK's 10 there, is the dissolving 8 mirrored: mkinputs.RTELE_STEPS shows that frame turned)


def pan(order, k):
    """MK's camera pan (px, screen less world) at the frame capture pose k first shows."""
    return -PAN * max(0, order.index(k) - PAN_FROM)


def main():
    src = os.path.join(D, 'teleport')
    poses = np.load(os.path.join(src, 'indexed.npy'))
    anchors = json.load(open(os.path.join(src, 'anchors.json')))
    order = [int(t) for t in open(os.path.join(src, 'order.txt')).read().split()]
    W = poses.shape[2]
    here_x, floor = anchors[0][0] - pan(order, 0), anchors[0][1]      # his stance, where he stood
    there_x = anchors[15][0] - pan(order, 15)                          # his stance where he lands
    out_p, out_a = [], []
    for k, part in PARTS:
        p = poses[k].copy()
        if part == 'here':
            p[:, SPLIT:] = 0
        elif part == 'there':
            p[:, :SPLIT] = 0
        assert p.any(), (k, part)
        x = (there_x if part == 'there' else here_x) + pan(order, k)
        # feet on his floor; a pool reaching further down is lifted no more than the frame needs
        y = max(floor, int(np.nonzero(p)[0].max()) + 1 - CROP_DOWN)
        if part == 'there':
            p, x = p[:, ::-1], W - 1 - x
        out_p.append(p)
        out_a.append([int(x), int(y)])
    out = os.path.join(D, 'teleport_split')
    os.makedirs(out, exist_ok=True)
    np.save(os.path.join(out, 'indexed.npy'), np.array(out_p))
    json.dump(out_a, open(os.path.join(out, 'anchors.json'), 'w'))
    json.dump(json.load(open(os.path.join(src, 'cram.json'))), open(os.path.join(out, 'cram.json'), 'w'))
    open(os.path.join(out, 'order.txt'), 'w').write(' '.join(map(str, range(len(out_p)))))
    from PIL import Image
    cram = json.load(open(os.path.join(src, 'cram.json')))
    pal = np.array([((c & 7) * 36, ((c >> 3) & 7) * 36, ((c >> 6) & 7) * 36) for c in cram], np.uint8)
    pal[0] = (40, 40, 60)
    ims = [Image.fromarray(pal[p]).crop((x - 70, y - 130, x + 70, y + 20)) for p, (x, y) in zip(out_p, out_a)]
    sheet = Image.new('RGB', (140 * len(ims), 150))
    for i, im in enumerate(ims):
        sheet.paste(im, (140 * i, 0))
    sheet.save(os.path.join(out, 'contact.png'))
    print(f'{len(out_p)} poses -> {os.path.relpath(out, ROOT)}')


if __name__ == '__main__':
    main()
