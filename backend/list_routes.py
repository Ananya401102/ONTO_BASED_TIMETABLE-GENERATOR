from app import create_app

app = create_app()
for rule in sorted(app.url_map.iter_rules(), key=lambda item: item.rule):
    if rule.endpoint == 'static':
        continue
    print(rule.rule)
