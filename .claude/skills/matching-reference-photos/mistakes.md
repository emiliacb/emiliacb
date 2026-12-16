# Common mistakes

The full list for matching-reference-photos.

- Checking only data-sheet numbers (length, span, angles): right size, wrong shape.
- Modelling from memory of "what this kind of object looks like": you get the generic one.
- Giving up on photos after one rate-limit error.
- Matching a sister model or a different version than the one asked for.
- Invented paint or markings, or a light underside when the photos show it dark.
- Moving the camera until each part lines up on its own: the overlay then proves nothing.
- Comparing only silhouettes or outline overlays: they check the camera, not the shape.
- Explaining away a difference the crops show with a measurement of where one point is.
- Reviewing your own work and finding it good: use the fresh reviewer, and answer it with images.
- Comparing crops from a camera that is a few percent off: every difference you then see is the camera's, not the model's.
- Listing a difference as a number ("40 px lower") without saying what the real shape is and what geometry makes it.
- Fixing a difference and not re-rendering the same crop to look again.
- A sweep of tiny thumbnails with no photos next to them.
- Comparing at a different lens: perspective changes proportions as much as a geometry error does.
- Cutting a hollow and throwing the cutter away: the void then can't be rendered, measured or compared on its own.
- Judging an opening by its outline in one photo, or by its IoU: a wrong mouth matched one view (IoU 0.86) and missed another (area 1.74).
- Comparing each feature in its own crop and never following a large surface to its end. On a test body whose side fairing ran to the far end, model a short pod: 5 of 5 reviewers given crops, cells and traces listed the pod, the mouth and the lip, and none said where the surface ended; asked to state its end, they read "blends in" where it went on; asked to follow each boundary until the boundaries meet, 5 of 5 found it running to the end.
- Reading by eye where a faint boundary ends. Dark-on-dark creases of 3.7–5.8 levels ran to the far end; 1 of 8 reviewers read one to its end and 7 of 8 called the model's shorter panel extra relief. Measure each end with `follow_line.py` (method 5).
