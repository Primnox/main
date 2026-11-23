import importlib.util, sys
sys.path.insert(0, r"C:\project\backend\tests")
spec = importlib.util.spec_from_file_location("primnox_docs", r"C:\project\backend\primnox2\sandbox\doc_themes.py")
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
from deck_audit import DesignSystem, audit
def deck(path, theme):
    d = m.Deck(path, theme=theme, title="How Forests Store Carbon.", subtitle="A ten minute talk for Year 11")
    d.notes("Open by asking who has planted a tree.")
    d.kpi("Why forests matter", [("Carbon held", "861 Gt", "in the world's forests"), ("Land cover", "31%", "of Earth's land"), ("Each year", "2.6 Gt", "absorbed from the air")])
    d.section("How it works", "From air to wood", number="01")
    d.process("From air to wood", ["Leaves take in CO2", "Sunlight splits water", "Sugar is made", "Sugar becomes wood"])
    d.compare("Old forest vs new plantation", "Old forest", ["Stores more carbon per hectare", "Richer soil and wildlife"], "New plantation", ["Grows fast at first", "Often one species only"])
    d.chart("Where the carbon sits", ["Soil", "Trees", "Dead wood", "Litter"], {"Share": (44, 42, 8, 6)}, kind="doughnut")
    d.chart("Carbon stored by forest type", ["Tropical", "Temperate", "Boreal"], {"Gt": (471, 119, 272)}, kind="bar")
    d.table("Top forest countries", [["Country", "Forest area", "Share of land"], ["Russia", "815 Mha", "50%"], ["Brazil", "497 Mha", "59%"], ["Canada", "347 Mha", "38%"], ["USA", "310 Mha", "34%"]])
    d.bullets("What you can do", ["Plant native trees", "Use less paper", "Support [local group name]"])
    path = d.save()
    t = m.surfaces(dict(m.theme(theme))); t.pop("dark", None)
    cov = d._cover()
    system = DesignSystem(palette={v.upper() for k, v in t.items() if isinstance(v, str)} | {cov[k].upper() for k in ("text","muted","ghost","accent") } | {"FFFFFF"},
        font_sizes=set(m.SCALE.values()), fonts={m.DISPLAY_FONT, m.BODY_FONT, m.MONO_FONT}, grid_pt=m.GRID, min_readable_pt=m.MIN_READABLE_PT)
    found = audit(path, system)
    errs = [f for f in found if f.severity == "error"]
    warns = [f for f in found if f.severity != "error"]
    print(theme, "audit errors:", len(errs), "warnings:", len(warns))
    for f in (errs + warns)[:8]: print("   ", f)
for th in ("forest", "midnight"):
    deck(f"ppt4/{th}.pptx", th)
