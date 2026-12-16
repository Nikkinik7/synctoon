# Premium light — what turned "cheap" into "premium" (Version 6, video 2)

The characters were close to the reference and the story was fine. The thing that was way off was **light**.
Everything here is already built into the code: pick **Lite** or **Full** when you render (`render.command`).

## The method (every step works the same way)
**A number → a comparison → a prompt.** Never ask Claude "what do you think is missing?" — it has no taste.
1. Take ~20 frames of the reference channel and ~20 frames of yours.
2. Ask Claude to MEASURE both with code (no opinions): brightness, shadow area, colour saturation, contrast, line thickness, character shapes. One table, and name the column with the biggest difference.
3. Fix only that column, render, measure again. Keep every version.

What we found (reference vs ours at the start): brightness 62 vs 78 (/100), shadow area 23 % vs 8 %, saturation ~45 % vs 48 % (close).

## The two light tiers in the code
| Tier | What you get | Use it when |
|---|---|---|
| **Lite** (default) | Premium light + colour only: sun shadows across the whole frame, darker mids + soft highlight roll-off, no milky glow, colours that don't burn in the sun, rich sunsets, soft shadow edges, warm asphalt + paving texture, no purple "AO" on faces | Calm stories, lots of daylight, simpler look |
| **Full** | Lite + ball-shaped face shading that follows the sun every frame (soft chin, hat-brim shadow, warm-grey shade), brush-like line weight (thick bottom-right), wedge eyebrows, solid black glasses | Character-heavy stories, close-ups, when you want the most "premium" feel |
Our advice: render a preview in **both** and pick the one that fits your story. `render.command` → LIGHT → 3) Both.
Code: Lite = `code/src/engine/look/*` + `code/src/engine/chars/*`; Full swaps in `code/src/engine/chars_full/*` (see `remotion.config.ts`).

## The steps (the prompts we used — copy them)
**Light 1 · Let the whole city cast shadows.** In the reference, buildings throw long shadows across the street: the bottom of the frame falls into shade, the middle is lit like a stage, your eye goes to the character. Ours: the whole street flat in the sun. Cause: the sun's shadow box only covered ~11 m around the character (`look.ts → shadow.extent`).
> Only 8% of my frame is in shadow; the reference is around 23%. Make the sun's shadows cover the whole frame, not just the area around the character. The bottom of the frame should fall into shade, the middle stays lit. Measure again after every change.

**Light 2 · No milky haze, no burnt sun.** A glow (bloom) effect put a white halo on anything slightly bright; sunny areas burnt out (sidewalk almost white, sign text fading). In the reference only real lights glow (a lamp, a window) and brick stays red, wood stays orange.
> There is a milky haze over the whole picture. Let only the brightest highlights glow, nothing else. Sunny areas must keep their colour: brick stays red, wood stays orange, sign text stays readable. Bring the average brightness close to the reference and measure again.

**Light 3 · The faces.** Flat white discs vs faces like a ball: middle white, the edge — especially the chin — falls off softly into shade. Not half light / half dark, just a little depth. A painted-on crescent looks fake when the camera moves.
> The face shadow is painted on: when the camera moves, it stays in the same place. Every frame, work out where the sun is relative to the camera and each character, and put the soft shade on the side away from the sun. Faces should look like a ball: white in the middle, softly darker toward the edge and the chin.

**Two bugs (cost a whole day) — lesson: ask for the CAUSE, not just the fix.**
- Some characters had no face shading at all: characters facing left are a separate mirrored copy, and the shading code didn't recognise that copy (fixed in `chars_full/rig.tsx`, the `(\|inkM)?` part).
> Some characters get no face shading at all (e.g. the one at 38 s). Don't change any values. Find out WHY the shading never reaches them, show me the exact cause, then fix it.
- Half of some faces turned purple in crowds: not the face shading — the contact-shadow (AO) effect darkened faces of people standing behind each other (fixed: AO skips paper-white faces).
> In the crowd scenes, half of some faces turns dark purple. Check whether this really comes from the face shading or from another effect. If it's the contact-shadow (AO) pass, keep that effect off the white faces.
- Shade colour: purple looked ugly on a warm street → soft warm grey.
> The face shade is purple and it looks ugly in our warm street. Make it a soft warm grey that matches the street light. Warm, not purple. Keep the same softness.

**Light 4 · The sunset.** Ours was washed-out pink and pastel, far brighter than the reference. Three causes: haze too close, sun too pale, sky light turning everything pink. Reference sunsets: deep orange, dark violet, an energetic sky.
> Our sunset scenes look washed-out, pink and pastel, like a milky fog. The reference sunsets are rich: deep orange, dark violet, an energetic sky. Push the haze back, make the sun a deeper orange, stop the sky light turning everything pink. Match the reference brightness and measure again.

**The lines.** Same thickness everywhere looks like computer art. In the reference the outline is thick in one place, thin in another — and the thick part is almost always bottom-right (34 of 38 heads we checked, day, night and indoors).
> Our outlines have the same thickness everywhere, like vector art. Measure the outlines in the reference frames at equal head size: where are they thick, where thin? Then copy it: thick at the bottom-right, thin at the top-left, with a warm brown-black ink.

**Eyebrows + glasses.** Two simple lines → heavy wedges that taper to a sharp point (the angle carries the expression). Grey, faint glasses → bold and black.
> Our eyebrows are two simple lines. In the reference they are heavy wedges that taper to a sharp point, and the angle carries the expression. Make our eyebrows like wedges.

## Checks after every light change
- Compare 20 frames of yours vs the reference again (same table). Day and sunset scenes separately.
- Look at close-ups, crowds (purple halves?), left-facing characters (shading missing?), signs (readable?), sidewalks (white?).
- Before/after: render the same shot twice and compare side by side — same moment on both sides.
