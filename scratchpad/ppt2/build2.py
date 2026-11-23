import importlib.util
spec = importlib.util.spec_from_file_location("primnox_docs", r"C:\project\backend\primnox2\sandbox\doc_themes.py")
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
d = m.Deck("ppt2/t2.pptx", theme="paper", title="How Solar Panels Work", subtitle="Turning sunlight into electricity")
d.kpi("Why sunlight is worth catching",[("Sunlight at noon","1,000 W","per square metre on a clear day"),("Typical panel","~20%","of that light becomes electricity"),("Lifespan","25+ years","most panels are guaranteed this long")])
d.process("From sunlight to your socket",["Light hits the cell","Electrons break free","Electric field pushes them one way","Current flows as DC","Inverter converts to AC"])
d.process("Three steps",["Collect","Convert","Deliver"])
d.kpi("Four numbers",[("A","12","x"),("B","34","y"),("C","56","z"),("D","78","w")])
print(d.save())
