# When references disagree

Detail for the matching-reference-photos checklist: what to do when photos, variants or drawings disagree.

## When references disagree
- **Different airframes of the same variant** (other serial numbers, stores, probes, paint): write in `SOURCES.md` which one each photo shows, and model the one you are asked for. Give each photo's comparison build that airframe's own stores, probes and paint behind a flag, so they are not counted as form differences, and say in each `DIFFS.md` row which photo it comes from.
- **Sister variants** (another country's version, a later upgrade, a museum airframe): use them for shapes they share, never for the parts that differ (tanks, antennas, paint). Mark every photo with its variant in `SOURCES.md` and say in `DIFFS.md` which rows rely on a sister variant.
- If only sister-variant photos are available, compare only the shared shapes, leave the exact-variant rows open, and tell the user which photos of the exact variant would close them.
**Two well-solved photos disagree about one shape** (both cameras have small residuals, but one photo's crops say the part is one shape and the other's another). Work through these in order, and write each step's result in that row of `DIFFS.md`:
1. Check both cameras' labels again (4a step 3) and that neither solution is mirrored or depth-flipped: one wrong label makes a good-looking camera lie about one part.
2. Check what each photo shows: which airframe or unit (serial, stores, probes, paint), which variant, which pose of the moving parts, and whether the part sits near the frame edge where lens distortion bends it.
3. Look for another shape parameter, not the one you were tuning, that explains both photos: a section's height instead of the part's length, a camber, twist or rake instead of a position, a fillet instead of an offset. Try it, re-render both photos' crops, and compare.
4. Keep a change only if both photos' crops get closer. A change that fixes one photo and makes the other worse is reverted, with its before and after crops of both in the row.
5. If nothing explains both, leave the row open with both photos' crops, both cameras' residuals near the part, what each photo shows (step 2) and the parameters you tried, and ask the user which photo to trust.

Photos of the exact variant beat drawings: three-views are often redrawn, low-resolution and inconsistent between their own views. Where they disagree, measure both, choose one and write the choice and the size of the difference in the README.
