# Photos, features and the low-res sweep

Detail for steps 1–3 of the matching-reference-photos checklist.

## 1. Get the photos (mandatory)
- At least **8 references**: side profile, front, rear, top (planform), underside, 3/4 front low, 3/4 rear high, and close-ups of each distinctive feature. A three-view drawing is the best single source for proportions.
- Use the exact variant the brief names; a sister model or a later version has different details. Write in `refs/SOURCES.md` what each photo shows and which variant it is.
- **Wikimedia Commons**: the API (`commons.wikimedia.org/w/api.php`, `prop=imageinfo&iiprop=url&iiurlwidth=1280` gives a thumbnail URL) and `upload.wikimedia.org`. Send a descriptive `User-Agent` (no personal data). Make one request at a time, ≥ 1 s apart.
  - "too many requests", HTTP 429 or `cirrussearch-too-busy-error` are temporary: wait minutes, not seconds, and retry.
  - `generator=categorymembers` on the object's category avoids the search backend when search is busy.
- Other sources: the Wikipedia article's `/api/rest_v1/page/media-list/<title>`, museum, manufacturer and air-force/navy pages, and three-view drawings.
- Save each image in `refs/` with its URL and licence in `refs/SOURCES.md`.
- A rate limit can last the whole session. If the first downloads fail, **ask the user for photos right away** and keep trying other sources while you wait.
- **If no photo can be fetched, stop and tell the user**, and ask them for photos. Don't deliver a replica checked only against numbers as if it matched; this overrides any "don't stall" advice.
- Prefer sharp, high-resolution photos of the exact variant, parked or in flight. Parts that move (gear, flaps, trimmed surfaces) get each photo's own pose (4, camera.md).
- If a category is missing (no rear or top photo), say so in `SOURCES.md` and the README, use the three-view for it, and ask the user.

## 2. Feature list before modelling
From the photos, write `refs/FEATURES.md`: the features that make this object *this one* and not a look-alike. For each feature, give where it is, what shape it has and how big it is relative to a known length. Look at each photo for:
- the silhouette from each axis;
- section shapes at several stations (round, oval, flat-sided, a tapered box);
- where things start and end along the length;
- the bumps, fairings, antennas, probes and markings that show in more than one photo.

**Critical parts.** In `FEATURES.md`, mark the parts that decide whether the object is recognised, and rank them. A part is critical when:
- it is unique to this object or variant;
- it has a complex 3D form: compound curves, concave or hollow shapes, a part standing off another, a join between parts;
- it is large in the photos or appears in many of them.

Expect 5–10 critical parts. Each one gets its own close comparison in 4b and 4d (differences.md, depth.md). For a critical part, a matching outline is never enough.

**Negative spaces.** List in `FEATURES.md`, as features of their own, every opening, hollow, duct, cavity, well, slot and gap where the background shows through between parts: a duct mouth, an exhaust, a wheel well, a magazine well, a trigger guard's opening, the gap between a handle and its body, a vent slot. For each: where its mouth lies and which way it faces, its outline, what shows through it (sky, inner walls, a part inside), how deep the photos let you see, and which photos show it. A negative space of a critical part is critical too, and so is one with a 3D form of its own (a duct that turns, a raked mouth). Each gets the comparison of 4f (voids.md).

Each feature must be traceable to a photo. Include the **paint scheme and markings** of the exact airframe or unit: colours of every surface (underside too), numbers, insignia and where they sit. Don't invent markings.

## 3. Low-res sweep of the model
Render the GLB at ~480 px, 16 spp with even light, from a ring of views:
- 8 azimuths at a low and a high elevation;
- straight side, front, rear, top and bottom.

Frame each view tight: the object fills ≥ 70 % of the frame. A plane that fills a quarter of a thumbnail hides every shape error.

For straight views use a narrow lens from far away (near-orthographic; Jolteon has no orthographic camera). `fov=` is clamped silently at 5°: for narrower views (telephoto photos often need 2–4°) set `lens=` in mm, which is not clamped.

Pair every sweep view with the reference photo closest to that angle, side by side in one sheet. View it and list every difference. A view with no photo near it is a gap: look for one or ask the user.
