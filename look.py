"""The look of the planner: a mail room. Only HTML and pictures, no decisions."""
import re
from base64 import b64encode
from html import escape

INK, CORAL, BLUE, GREY, PAPER = "#3B1636", "#E4572E", "#3D5A98", "#B9A3B3", "#FFFDFB"

CSS = """<style>
[data-testid="stMainBlockContainer"]{max-width:1160px;padding-top:3.4rem}
.rp-head{background:#3B1636;color:#F6F0F3;padding:1.5rem 1.8rem 1.4rem;display:flex;flex-wrap:wrap;gap:.4rem 2.5rem;align-items:baseline}
.rp-head b{font:400 clamp(2rem,4.4vw,3.1rem)/1.05 "Young Serif",serif}
.rp-head span{flex:1 1 20rem;max-width:34rem;line-height:1.45;color:#E6D3E0}
.rp-air{height:10px;background:repeating-linear-gradient(115deg,#E4572E 0 22px,#F6F0F3 22px 34px,#3D5A98 34px 56px,#F6F0F3 56px 68px)}
.rp-rack{border:0;margin:0}
.rp-rack h3{font:400 1.75rem/1.2 "Young Serif",serif;margin:0 0 .3rem;padding:0}
.rp-rack p{margin:0 0 .8rem;line-height:1.5}
.rp-rack img{display:block;width:100%;border-bottom:3px solid #3B1636}
.rp-scale{display:grid;grid-template-columns:repeat(10,1fr);text-align:center;font-size:.85rem;padding-top:.3rem}
.rp-key{display:inline-block;width:1.05em;height:.72em;margin:0 .35em 0 0;border:1px solid #3B1636;background:#FFFDFB}.rp-key.on{background:#E4572E}
.rp-scale i{font-style:normal}
.rp-sums{display:flex;flex-wrap:wrap;gap:.3rem 2.2rem;margin:.9rem 0 .3rem}.rp-sums b{font:400 1.55rem "Young Serif",serif;margin-right:.4rem}
.rp-letter{padding:12px;background:repeating-linear-gradient(135deg,#E4572E 0 18px,#FFFDFB 18px 30px,#3D5A98 30px 48px,#FFFDFB 48px 60px)}
.rp-letter>div{background:#FFFDFB;padding:1.4rem 1.5rem 1.6rem;min-height:330px;color:#3B1636}
.rp-top{display:flex;justify-content:space-between;gap:1rem;margin-bottom:1.3rem}
.rp-to{font-size:.95rem;line-height:1.5}.rp-to b{display:block;font:400 1.25rem "Young Serif",serif}
.rp-stamp{flex:none;position:relative;width:92px;height:108px;padding:7px;background:radial-gradient(circle at 5px 5px,#FFFDFB 3px,transparent 3.5px) -5px -5px/10px 10px,#EBDFE6}
.rp-stamp>.v{height:100%;background:#E4572E;color:#2A0D26;text-align:center;padding-top:20px;font-size:.78rem;line-height:1.2}
.rp-stamp b{display:block;font:400 1.75rem/1.1 "Young Serif",serif}
.rp-mark{position:absolute;left:-74px;top:26px;width:88px;height:88px;border:3px double currentColor;border-radius:50%;display:grid;place-content:center;text-align:center;font-weight:700;font-size:.8rem;line-height:1.15;transform:rotate(-14deg);background:#FFFDFBd0}
.rp-mark.ok{color:#22613F}.rp-mark.no{color:#A81E1E}
.rp-text{font:400 1.12rem/1.65 "Young Serif",serif;white-space:pre-wrap;overflow-wrap:anywhere}
.rp-text mark{background:#FFD2C4;color:inherit;border-bottom:2px solid #A81E1E}
.rp-cards{display:grid;grid-template-columns:repeat(3,1fr);gap:1.1rem;margin:.6rem 0 1.2rem}
.rp-card{background:#FFFDFB;border:1px solid #CDB7C6;border-top:8px solid #3D5A98;padding:1.1rem 1.2rem 1.2rem;color:#3B1636}.rp-card.hot{border-top-color:#E4572E}
.rp-card h3{font:400 1.35rem/1.25 "Young Serif",serif;margin:0;padding:0}.rp-card p{margin:.25rem 0 .8rem;line-height:1.45}
.rp-card img{display:block;width:100%}.rp-card b{font:400 1.9rem "Young Serif",serif;margin-right:.4rem}
@media(max-width:900px){.rp-cards{grid-template-columns:1fr}}
@media(max-width:1100px){.rp-scale{font-size:.76rem}.rp-scale i{display:none}.rp-mark{left:-34px;top:62px;width:74px;height:74px;font-size:.68rem}}
@media(max-width:640px){.rp-head{padding:1.1rem 1.1rem}.rp-scale{font-size:.62rem}.rp-scale i{display:none}.rp-letter>div{padding:1rem}}
</style>"""


def image(svg: str, alt: str = "") -> str:
    """Streamlit removes inline SVG, so pictures travel as image data."""
    return f'<img alt="{escape(alt)}" src="data:image/svg+xml;base64,{b64encode(svg.encode()).decode()}">'


def head(title: str, text: str) -> str:
    return f'<div class="rp-head"><b>{escape(title)}</b><span>{escape(text)}</span></div><div class="rp-air"></div>'


def rack(risk, chosen, cost: float, profit: float) -> str:
    """Every customer is one envelope, sorted into ten slots by risk. Red envelopes get an offer."""
    across, w, h, gap = 8, 10.6, 7, 2
    slots = [[] for _ in range(10)]
    for r, c in sorted(zip(risk, chosen, strict=True), key=lambda x: x[1]):
        slots[min(int(r * 10), 9)].append(c)
    rows = max(-(-len(s) // across) for s in slots)
    slot, height = 112, rows * (h + gap) + 8
    parts = []
    for i, letters in enumerate(slots):
        if i:
            parts.append(f'<path d="M{i * slot},0V{height}" stroke="#CDB7C6"/>')
        for k, on in enumerate(letters):
            x, y = i * slot + 6.5 + (k % across) * (w + gap), height - (k // across + 1) * (h + gap)
            parts.append(f'<use href="#{"b" if on else "a"}" x="{x:.1f}" y="{y:.1f}"/>')
    shape = "".join(f'<g id="{n}"><rect width="{w}" height="{h}" fill="{f}" stroke="{INK}" stroke-width=".55"/>'
                    f'<path d="M0,0L{w / 2},{h * .55}L{w},0" fill="none" stroke="{INK}" stroke-width=".45"/></g>'
                    for n, f in (("a", PAPER), ("b", CORAL)))
    picture = image(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {slot * 10} {height:.0f}"><defs>{shape}</defs>{"".join(parts)}</svg>',
                    f"{len(risk)} customers sorted by risk, {int(sum(chosen))} of them get an offer")
    n = int(sum(chosen))
    title = f"{n:,} letters are worth sending" if n else "No letter pays off with these assumptions"
    return (f'<div class="rp-rack"><h3>{title}</h3><p>Each envelope is one of {len(risk):,} customers, sorted by the chance that they leave. '
            f'<span class="rp-key on"></span>gets an offer &ensp;<span class="rp-key"></span>gets none</p>{picture}<div class="rp-scale">'
            + "".join(f"<span>{i * 10}–{i * 10 + 10}<i>%</i></span>" for i in range(10))
            + f'</div><div class="rp-sums"><span><b>€{cost:,.0f}</b>cost</span><span><b>€{profit:,.0f}</b>expected profit</span></div></div>')


def letter(customer: str, credit: float, text: str, patterns, ok: bool) -> str:
    """The draft as a letter. Words that break a rule are marked."""
    spans = sorted(m.span() for p in patterns for m in re.finditer(p, text, re.IGNORECASE) if m.group())
    body, at = "", 0
    for start, end in spans:
        if start >= at:
            body += f"{escape(text[at:start])}<mark>{escape(text[start:end])}</mark>"
            at = end
    body += escape(text[at:])
    mark = '<div class="rp-mark ok">RULES<br>PASSED</div>' if ok else '<div class="rp-mark no">HELD<br>BACK</div>'
    return (f'<div class="rp-letter"><div><div class="rp-top"><div class="rp-to">To customer<b>{escape(customer)}</b></div>'
            f'<div class="rp-stamp"><div class="v"><b>{credit:g} €</b>credit</div>{mark}</div></div><div class="rp-text">{body}</div></div></div>')


def postcards(groups) -> str:
    """One card per customer group. Of 100 envelopes, the red ones are customers who left."""
    cards = []
    for name, text, share, left in groups:
        n = round(left * 100)
        cells = "".join(f'<rect x="{i % 20 * 12}" y="{i // 20 * 9}" width="10" height="7" fill="{CORAL if i < n else PAPER}" '
                        f'stroke="{INK}" stroke-width=".5"/>' for i in range(100))
        picture = image(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="-1 -1 240 45">{cells}</svg>', f"{n} of 100 customers left")
        cards.append(f'<div class="rp-card{" hot" if left > .3 else ""}"><h3>{escape(name)}</h3><p>{share:.0%} of customers. {escape(text)}</p>'
                     f'<div><b>{n} of 100</b>left</div>{picture}</div>')
    return f'<div class="rp-cards">{"".join(cards)}</div>'
