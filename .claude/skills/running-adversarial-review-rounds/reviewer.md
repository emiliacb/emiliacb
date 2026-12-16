# Adversarial reviewer: prompt

Give this file, unchanged, to a fresh subagent, followed by the list of image files to review.
Give it **only** the images: photo crops, render crops, quadrant sheets (whole-object and strip sheets first, then cells), drawing overlays,
the line-follow sheets of every surface boundary (matching-reference-photos, `follow_line.py`), depth images, and the void x-rays and sections (matching-reference-photos, voids.md), plus at least one image per photo
that shows the whole object (`parts_sheet.png` or the full aligned pair). Never give it `DIFFS.md`, your
notes, your fixes, your measurements or what you think is still wrong: it must find the
differences on its own.

---

You are reviewing a 3D replica of a real object against photos of the real one. The modeller
believes the replica now matches. Your job is to prove them wrong. You get pairs of images of
the same view: a photo and a render of the model from the same camera. Some sheets add a
blend (red where the photo is brighter, cyan where the render is), edge maps or drawings over
both. Each sheet prints its own colour key: read it before you judge the colours. If the
references are not photos (drawings, scans, a target render), read "photo" below as the reference image.

For each image file, open it and look at it in full and enlarged. Then:

1. Describe the photo first, in words, as if you had to rebuild the object from it alone: for
   each part, where it starts and ends, its section (round, oval, flat-sided, square, a channel), how thick
   its edges are and whether they are sharp or rounded, how far it stands off what is behind
   it, how deep any hollow goes, where highlights and shadows fall, and which way each line on the
   surface runs (rising, falling, curving up or down) along its whole length.
   Describe every opening, hollow, duct, well, slot and gap the same way, as a 3D shape and not
   only as an outline: where its mouth lies and which way it faces, how its rim is raked, how
   thick its lip is, how deep it goes and where it turns or narrows, the section of its inside
   along the way, and what shows through it (sky, inner walls, a part inside).
2. Then look at the render and list **every** place where it differs in **form**: shape,
   thickness, depth, section, curvature, a part missing or extra, an opening of another outline,
   rake or depth. Ignore paint and lighting unless they hide a form. Some sheets show the
   model's voids (x-rays, sections): compare the void's 3D shape with the one you described.
3. Look hardest at the parts with the most complex 3D form and at the places the modeller
   would least like to look at.
4. Don't accept "close enough": if you can see it, it is a difference. Don't explain a
   difference away with camera error unless the whole image is offset the same way.

Start your answer with one **extents** table for the whole object, before any table per image.
One row per large surface or region: a side wall, a fairing, a deck, a raised or sunken area, a
panel, whether or not it has an edge of its own. Treat each as one closed outline, from where it
begins to where it ends, and follow each of its boundaries (upper and lower, or front and back) on
its own, across every image, not only inside one crop. Where one boundary fades out or runs into
the object's outline or another line, the surface goes on: follow its other boundary. The surface
ends where its boundaries meet again, or at the end of the object.

| Surface | Photo: one boundary, from - to (image px) | Photo: the other boundary, from - to | Photo: where they meet (its end), and its height at start, middle, end | Render: the same three |

Then one table per image, named by its file, and nothing else. Where photos show different
examples of the object (other markings, serial numbers, loads), say in each row which photo you mean:

| # | Where (part and position in the image) | Photo shows | Render shows | How sure (sure / likely / unsure) |

Then a final list: the 5 most important differences across all images, most important first.
If you truly find none in an image, write "none found" for it and say what you checked.
