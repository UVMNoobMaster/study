#!/usr/bin/env python3
"""Make src/font.js: the letters that PDF files need, cut out of DejaVu Sans Mono.

usage: python3 tools/make_font.py [folder with DejaVuSansMono.ttf and -Bold.ttf]
The folder of the fonts also has their licence, or it is taken from the font
itself. Needs fontTools (pip install fonttools). It only has to run again when
other letters are wanted."""
import base64
import io
import os
import sys

from fontTools import subset
from fontTools.ttLib import TTFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FOLDER = "/usr/share/fonts/truetype/dejavu"
# all printable characters of ASCII, and the signs that rtlsch writes itself
LETTERS = list(range(0x20, 0x7F))+[ord(c) for c in "…⟨⟩≥≤×±°µ→←"]
# only these tables are read from a font inside a PDF file
TABLES = ("head", "hhea", "hmtx", "maxp", "loca", "glyf", "cmap")


def cut(path):
  """The font with these letters only, without hints, as bytes."""
  options = subset.Options()
  options.hinting = False
  options.layout_features = []
  options.name_IDs = []
  options.notdef_outline = True
  options.drop_tables += ["OS/2", "post", "name", "GSUB", "GPOS", "GDEF", "kern", "gasp", "FFTM"]
  font = TTFont(path)
  maker = subset.Subsetter(options)
  maker.populate(unicodes=LETTERS)
  maker.subset(font)
  for tag in list(font.keys()):
    if( tag!="GlyphOrder" and tag not in TABLES ):
      del font[tag]
  out = io.BytesIO()
  font.save(out)
  ids = {code: font.getGlyphID(name) for code, name in font.getBestCmap().items()}
  missing = [chr(c) for c in LETTERS if c not in ids]
  if( missing ):
    raise SystemExit("not in "+path+": "+" ".join(missing))
  return out.getvalue(), ids


def facts(path):
  """What the description of a font in a PDF file asks for, per 1000."""
  font = TTFont(path)
  per = 1000/font["head"].unitsPerEm
  head = font["head"]
  return {
    # DW in a PDF file has to be a whole number: some programs ignore others
    "wide": round(font["hmtx"]["a"][0]*per),
    "box": [round(v*per) for v in (head.xMin, head.yMin, head.xMax, head.yMax)],
    "up": round(font["hhea"].ascent*per),
    "down": round(font["hhea"].descent*per),
    "cap": round(font["OS/2"].sCapHeight*per) if hasattr(font["OS/2"], "sCapHeight") else 729,
  }


def licence(path):
  """Copyright and licence that the font carries in its names."""
  names = TTFont(path)["name"]
  text = "\n\n".join(names.getDebugName(k) or "" for k in (0, 13))
  return "\n".join(line.rstrip() for line in text.replace("\r", "").replace("*/", "* /").split("\n")).strip()


def entry(path):
  f = facts(path)
  data, ids = cut(path)
  text = base64.b64encode(data).decode()
  lines = "\n     +".join("'"+text[i:i+120]+"'" for i in range(0, len(text), 120))
  codes = sorted(ids)
  letters = "".join("\\u%04x" % c if c>126 else ("\\"+chr(c) if chr(c) in "'\\" else chr(c)) for c in codes)
  return "{\n    wide: %s, box: [%s], up: %d, down: %d, cap: %d\n   ,letters: '%s'\n   ,ids: [%s]\n   ,data: %s\n  }" % (
    f["wide"], ", ".join(map(str, f["box"])), f["up"], f["down"], f["cap"], letters, ", ".join(str(ids[c]) for c in codes), lines), len(data)


def main():
  folder = sys.argv[1] if len(sys.argv)>1 else FOLDER
  plain, n1 = entry(os.path.join(folder, "DejaVuSansMono.ttf"))
  bold, n2 = entry(os.path.join(folder, "DejaVuSansMono-Bold.ttf"))
  with open(os.path.join(ROOT, "src", "font.js"), "w", encoding="utf-8") as fh:
    fh.write("/* rtlsch font : the letters for PDF files. Made by tools/make_font.py, do not\n   edit. The outlines are those of DejaVu Sans Mono, reduced to ASCII and a\n   few signs. letters[i] is the glyph ids[i]. Copyright and licence of the font:\n\n"
      +licence(os.path.join(folder, "DejaVuSansMono.ttf"))+"\n*/\n"
      +"var RG = {\n  plain: "+plain+"\n ,bold: "+bold+"\n};\nif( typeof module!=='undefined' ) {\n  module.exports = RG;\n}\n")
  print("src/font.js: %d + %d bytes of font data" % (n1, n2))


if( __name__=="__main__" ):
  main()
