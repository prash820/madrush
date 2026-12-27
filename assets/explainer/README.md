# Explainer loop

`render.py` draws the Madrush brand explainer as flat motion graphics and writes PNG
frames. The repo ships the rendered outputs (`../demo.gif`, `../demo.mp4`); this is how
they are made, if you want to change the look.

It is on-brand by construction: Ink field, the stretched MADRUSH wordmark, exactly one
Rush-yellow block per surface, JetBrains Mono labels, the five lights, a verdict card.

## Fonts (not vendored)

Two open fonts, fetched into `fonts/` next to the script, not committed here:

```bash
mkdir -p fonts
curl -L -o fonts/Archivo.ttf        "https://github.com/google/fonts/raw/main/ofl/archivo/Archivo%5Bwdth%2Cwght%5D.ttf"
curl -L -o fonts/JetBrainsMono.ttf  "https://github.com/google/fonts/raw/main/ofl/jetbrainsmono/JetBrainsMono%5Bwght%5D.ttf"
```

Both are SIL Open Font License. Archivo by Omnibus-Type; JetBrains Mono by JetBrains.

## Render

```bash
python3 render.py                                   # needs Pillow; writes frames/

# crisp mp4
ffmpeg -framerate 30 -i frames/%04d.png -c:v libx264 -pix_fmt yuv420p -crf 18 \
  -preset slow -movflags +faststart ../demo.mp4

# looping gif for inline README autoplay
ffmpeg -framerate 30 -i frames/%04d.png -vf \
  "fps=15,scale=800:-1:flags=lanczos,palettegen=stats_mode=full" palette.png
ffmpeg -framerate 30 -i frames/%04d.png -i palette.png -lavfi \
  "fps=15,scale=800:-1:flags=lanczos[x];[x][1:v]paletteuse=dither=bayer:bayer_scale=3" \
  -loop 0 ../demo.gif
```
