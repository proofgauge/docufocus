"""Synthetic 1923 newspaper clipping — original pastiche, no third-party assets."""

from __future__ import annotations

from PIL import Image, ImageDraw, ImageFilter

from docufocus.fonts import load_font, text_size
from docufocus.geometry import Rect
from docufocus.samples.common import (
    SampleAsset,
    deckle_mask,
    draw_justified_block,
    lighthouse_plate,
    norm_rect,
    paper_sheet,
    rule,
)

COLUMN_ONE = [
    (
        "Harbour commissioners confirmed at noon that the north light has been "
        "restored after the autumn gale tore the gallery rail and flooded the oil "
        "store. Keepers reported the Fresnel lens unharmed, though two panes of "
        "the lantern glass must be replaced before winter traffic thickens."
    ),
    (
        "The tug Resolute stood by through the night while masons from the yard "
        "at Lowhaven shored the cracked plinth. By dawn the lamp was turning "
        "again, and the coastal steamers that had lain in the roads resumed "
        "their scheduled runs."
    ),
    (
        "A public subscription opened yesterday at the reading room will fund "
        "new storm shutters of oak. The mayor asked that gifts be left with the "
        "clerk before Saturday, when the harbour board sits to review accounts."
    ),
    (
        "Mr. Ellis of the chandler's shop has offered spare wick and lamp glass "
        "at cost. He told the clerk that the north light is the town's first "
        "duty in a hard season, and that no vessel should round the bar in darkness."
    ),
    (
        "Workmen will return at the next calm morning to set the new panes. "
        "Until that hour the lamp will burn behind the sound glass that remains, "
        "and the keepers will log every hour of the watch in the station book."
    ),
    (
        "The harbour master asks that masters of inbound steamers keep a copy "
        "of this notice on the bridge. The north light is again the leading mark "
        "for the Lowhaven roads."
    ),
]

COLUMN_TWO = [
    (
        "Captain H. Morrow of the packet Iris told this paper that the beam was "
        "visible from the outer bar at four miles, a welcome mark after three "
        "evenings of uncertain weather. He praised the keepers for remaining "
        "at their post."
    ),
    (
        "Mrs. Adele Voss, whose son tends the lamp, said the family kept a watch "
        "from the cliff path until the flash returned. She described the first "
        "turn of the lens as 'a small mercy after a long blow.'"
    ),
    (
        "The coastal inspector is expected on Friday's tide to sign the repair "
        "note. Until then the temporary rail remains lashed, and visitors are "
        "asked to keep off the gallery stair."
    ),
    (
        "Letters to the editor may be left at the Ledger office before noon. "
        "The editor will print a short list of subscribers in Saturday's edition, "
        "with the harbour board's leave."
    ),
    (
        "A second subscription book has been opened at the post office for those "
        "who cannot come to the reading room by day. The clerk will carry both "
        "books to the harbour board on Saturday."
    ),
    (
        "Children from the cliff cottages gathered shells for the keepers' garden "
        "wall, which the gale had opened in two places. The schoolmistress asked "
        "that their names be recorded with the repair fund."
    ),
]

COLUMN_THREE = [
    (
        "Shipping notices: the collier Brant clears for the northern coal ports "
        "on Thursday tide; the ferry Lark resumes the evening crossing; small "
        "craft are warned of floating timber near the east pier."
    ),
    (
        "The night mail from the city arrived two hours late, the coach having "
        "waited inland until the coast road was judged safe. Bags were sorted "
        "by lamplight at the post office on Pier Street."
    ),
    (
        "A meeting of boat owners will be held in the loft above the ropewalk "
        "at seven o'clock. The chair will take names for a volunteer watch on "
        "the east pier until the timber is cleared."
    ),
    (
        "The ferry Lark will keep a lantern at the bow on the evening crossing "
        "until the inspector signs the repair note. Foot passengers are asked "
        "to board from the west steps only."
    ),
    (
        "Weather: the glass is rising, wind west-north-west, sea moderate in "
        "the roads. The next spring tide is on Sunday morning. Small craft "
        "should not lie alongside the damaged east pier."
    ),
]


def generate_newspaper(seed: int = 1923) -> SampleAsset:
    width, height = 1680, 2280
    paper = paper_sheet(width, height, (214, 198, 162), seed, stain=0.28, fiber=0.16)
    draw = ImageDraw.Draw(paper)
    ink = (42, 32, 24)
    faded = (78, 62, 46)
    margin = 78

    mast = load_font("serif-bold", 92)
    kicker = load_font("serif", 22)
    headline = load_font("serif-bold", 58)
    deck = load_font("serif-italic", 28)
    body = load_font("serif", 24)
    small = load_font("serif", 17)
    caption = load_font("serif-italic", 18)

    title = "THE EVENING LEDGER"
    tw, _ = text_size(mast, title)
    draw.text(((width - tw) / 2, 70), title, font=mast, fill=ink)
    rule(draw, margin, width - margin, 178, ink, 3)
    rule(draw, margin, width - margin, 186, ink, 1)
    meta = "VOL. XLVII    ·    THURSDAY, 8 NOVEMBER 1923    ·    PRICE TWO CENTS    ·    LOWHAVEN"
    mw, _ = text_size(kicker, meta)
    draw.text(((width - mw) / 2, 198), meta, font=kicker, fill=faded)
    rule(draw, margin, width - margin, 236, ink, 1)

    head = "HARBOR LIGHT RESTORED AFTER AUTUMN GALE"
    hw, _ = text_size(headline, head)
    if hw > width - 2 * margin:
        headline = load_font("serif-bold", 50)
        hw, _ = text_size(headline, head)
    draw.text(((width - hw) / 2, 258), head, font=headline, fill=ink)
    sub = "Keepers report the lens unharmed; steamers resume the dawn passage"
    sw, _ = text_size(deck, sub)
    draw.text(((width - sw) / 2, 338), sub, font=deck, fill=faded)
    rule(draw, margin, width - margin, 384, ink, 1)

    col_gap = 28
    col_w = (width - 2 * margin - 2 * col_gap) // 3
    cols = [margin + i * (col_w + col_gap) for i in range(3)]
    y_body = 408
    plate_h = 300
    plate = lighthouse_plate(col_w, plate_h, seed + 3)
    paper.paste(plate, (cols[2], y_body))
    draw.rectangle((cols[2], y_body, cols[2] + col_w, y_body + plate_h), outline=ink, width=1)
    draw.text(
        (cols[2], y_body + plate_h + 8),
        "The north light, photographed at dusk.",
        font=caption,
        fill=faded,
    )

    columns = [COLUMN_ONE, COLUMN_TWO, COLUMN_THREE]
    column_bottom = y_body
    lede_bottom = y_body + 120
    for col, paragraphs in enumerate(columns):
        x0 = cols[col]
        x1 = x0 + col_w
        cy = y_body + (plate_h + 40 if col == 2 else 0)
        for index, para in enumerate(paragraphs):
            cy = draw_justified_block(draw, para, (x0, cy, x1, 1760), body, ink, 30)
            if col == 0 and index == 0:
                lede_bottom = cy
            cy += 18
        column_bottom = max(column_bottom, cy)

    for col in range(2):
        x_rule = cols[col] + col_w + col_gap // 2
        draw.line((x_rule, y_body, x_rule, column_bottom + 4), fill=(120, 100, 74), width=1)

    notices_y = min(column_bottom + 28, 1760)
    rule(draw, margin, width - margin, notices_y, ink, 2)
    draw.text(
        (margin, notices_y + 18),
        "HARBOUR NOTICES AND SMALL ADVERTISEMENTS",
        font=load_font("serif-bold", 22),
        fill=ink,
    )
    ads = [
        "LOWHAVEN ROPEWALK — Manila and hemp, cut to length. Apply at the west quay.",
        "READING ROOM — Bound gazettes for 1919–1922 now open to subscribers.",
        "WANTED — Steady lamp trimmer for the north light. Board found. Apply keeper.",
        "PACKET IRIS — Saloon berths remaining for the Saturday tide. Office on Pier Street.",
        "CHANDLER ELLIS — Wick, glass, and oil for the winter station. West quay, open till dusk.",
    ]
    ay = notices_y + 56
    for ad in ads:
        draw.text((margin, ay), ad, font=small, fill=faded)
        ay += 30

    foot_y = ay + 18
    rule(draw, margin, width - margin, foot_y, ink, 1)
    foot = (
        "Printed and published at the Ledger office, 14 Pier Street, Lowhaven."
        "  ·  Weather: gale easing, glass rising."
    )
    draw.text((margin, foot_y + 16), foot, font=small, fill=faded)
    draw.text(
        (margin, foot_y + 48),
        "ARCHIVE CLIPPING  ·  MUNICIPAL READING ROOM  ·  FOLIO 14-C",
        font=small,
        fill=(110, 88, 62),
    )

    content_bottom = min(height, int(foot_y + 96))
    paper = paper.crop((0, 0, width, content_bottom))
    height = content_bottom
    draw = ImageDraw.Draw(paper)

    crease = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    cd = ImageDraw.Draw(crease, "RGBA")
    cd.line((width // 2, 40, width // 2 + 8, height - 40), fill=(90, 70, 40, 38), width=3)
    crease = crease.filter(ImageFilter.GaussianBlur(radius=1.4))
    paper = Image.alpha_composite(paper.convert("RGBA"), crease).convert("RGB")

    mask = deckle_mask(width, height, seed + 9, inset=8)
    aged = Image.new("RGB", (width, height), (92, 74, 52))
    paper = Image.composite(paper, aged, mask)
    canvas = paper.size

    def mapped(x: float, y: float, w: float, h: float) -> Rect:
        return norm_rect(x, y, w, h, canvas)

    landmarks = {
        "masthead": mapped(margin, 70, width - 2 * margin, 110),
        "headline": mapped(margin, 252, width - 2 * margin, 68),
        "deck": mapped(margin, 332, width - 2 * margin, 42),
        "plate": mapped(cols[2], y_body, col_w, plate_h),
        "column": mapped(cols[0], y_body, col_w, max(72, lede_bottom - y_body - 4)),
        "lede": mapped(cols[0], y_body, col_w, max(72, lede_bottom - y_body - 4)),
        "notices": mapped(margin, notices_y, width - 2 * margin, 80),
        "clipping": mapped(0, 0, width, height),
    }
    return SampleAsset(
        name="newspaper",
        image=paper,
        landmarks=landmarks,
        citation_source="The Evening Ledger",
        citation_year="8 November 1923",
        citation_archive="Lowhaven Municipal Reading Room",
        title="Harbor Light Restored",
    )
