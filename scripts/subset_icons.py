"""Cut the 4 MB icon font down to the icons the UI uses. Re-run after adding an icon:
  pip install fonttools brotli && python scripts/subset_icons.py"""
from pathlib import Path

from fontTools import subset
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer

ICONS = """grid_view biotech play_circle compare_arrows forum menu grid_off error close check bolt verified
stop_circle arrow_back gavel warning upload_file summarize send thumb_up thumb_down expand_more""".split()
ui = Path(__file__).resolve().parents[1] / "ui"

font = TTFont(ui / "node_modules/material-symbols/material-symbols-outlined.woff2")
font = instancer.instantiateVariableFont(font, {a.axisTag: a.defaultValue for a in font["fvar"].axes})
cmap = font.getBestCmap()

# find the glyph each icon name turns into, through the font's ligature table
char_glyph = {chr(c): g for c, g in cmap.items()}
ligatures = {}
for lookup in font["GSUB"].table.LookupList.Lookup:
    for sub in lookup.SubTable:
        sub = getattr(sub, "ExtSubTable", sub)
        for first, items in getattr(sub, "ligatures", {}).items():
            for lig in items:
                ligatures[(first, *lig.Component)] = lig.LigGlyph
glyphs = []
for name in ICONS:
    glyphs.append(ligatures[tuple(char_glyph[c] for c in name)])

options = subset.Options(flavor="woff2", layout_features="*", layout_closure=False)
s = subset.Subsetter(options)
s.populate(text="".join(sorted(set("".join(ICONS)))), glyphs=glyphs)
s.subset(font)
font.flavor = "woff2"
out = ui / "src/fonts/icons.woff2"
font.save(out)
print(out, out.stat().st_size, "bytes,", len(ICONS), "icons")
